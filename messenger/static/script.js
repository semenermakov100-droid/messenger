const socket = io();
let username = "", avatar = "", currentUserLogin = "";
let currentRoomId = null;
let myFavorites = [];
let users = {};
let rooms = [];
let currentTab = "all";

// ===== Табы: все чаты / избранное =====
document.getElementById("tab-all").onclick = () => switchTab("all");
document.getElementById("tab-fav").onclick = () => switchTab("fav");

function switchTab(tab) {
    currentTab = tab;
    document.getElementById("tab-all").classList.toggle("active", tab==="all");
    document.getElementById("tab-fav").classList.toggle("active", tab==="fav");
    if(tab==="all") renderRoomsList();
    else renderFavorites();
}

// ===== Регистрация =====
document.getElementById("btn-register").onclick = () => {
    const l = document.getElementById("reg-login").value.trim();
    const p = document.getElementById("reg-pass").value.trim();
    const u = document.getElementById("reg-username").value.trim();
    const a = document.getElementById("reg-avatar").value.trim();
    if(!l||!p||!u){ alert("Введите все поля"); return; }
    socket.emit("register",{login:l,password:p,username:u,avatar:a});
};

socket.on("register_success", data => loginSuccess(data));
socket.on("register_failed", msg => alert(msg));

// ===== Вход =====
document.getElementById("btn-login").onclick = () => {
    const l = document.getElementById("login-login").value.trim();
    const p = document.getElementById("login-pass").value.trim();
    fetch("/login",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({login:l,password:p})
    })
    .then(res=>res.json())
    .then(data=>{
        if(data.success) loginSuccess(data);
        else alert("Логин или пароль неверны");
    });
};

// ===== Успешный вход =====
function loginSuccess(data){
    username = data.username;
    avatar = data.avatar;
    currentUserLogin = data.login;

    document.getElementById("auth").style.display="none";
    document.getElementById("app").style.display="flex";
    document.getElementById("username").textContent = username;
    document.getElementById("avatar").src = avatar;

    socket.emit("login_socket",{login:currentUserLogin});
    loadUsers();
    loadRooms();
    loadFavorites();
}

// ===== Онлайн =====
let onlineUsers = [];
socket.on("update_online", data => {
    onlineUsers = data;
    if(currentTab==="all") renderRoomsList();
});

// ===== Загрузка всех пользователей =====
function loadUsers(){
    fetch("/all_users")
    .then(res=>res.json())
    .then(us=>{
        users = {};
        us.forEach(u=>{
            if(u.login!==currentUserLogin) users[u.login] = u;
        });
        renderRoomsList();
    });
}

// ===== Загрузка комнат =====
function loadRooms(){
    fetch(`/my_rooms/${currentUserLogin}`)
    .then(res=>res.json())
    .then(data=>{
        rooms = data;
        if(currentTab==="all") renderRoomsList();
    });
}

// ===== Загрузка избранного =====
function loadFavorites(){
    fetch(`/favorites/${currentUserLogin}`)
    .then(res=>res.json())
    .then(data => {
        myFavorites = data.map(m=>m.id);
        if(currentTab==="fav") renderFavorites();
    });
}

// ===== Рендер списка комнат =====
function renderRoomsList(){
    const div = document.getElementById("chats");
    div.innerHTML = "";
    rooms.forEach(r=>{
        const d = document.createElement("div");
        d.className = "chat-item";
        d.textContent = r.name || "Без названия";
        // онлайн-дот для приватного чата
        if(!r.is_group && onlineUsers.includes(getOtherLogin(r))) {
            const dot = document.createElement("span");
            dot.className = "online-dot";
            d.appendChild(dot);
        }
        d.onclick = () => openRoom(r.id, r.name);
        div.appendChild(d);
    });
}

// ===== Получение логина другого пользователя для приватного чата =====
function getOtherLogin(room){
    const memberNames = room.name.split(",");
    return memberNames.find(n => n !== username) || "";
}

// ===== Открытие комнаты =====
function openRoom(roomId, name){
    currentRoomId = roomId;
    document.getElementById("chat-name").textContent = name;
    document.getElementById("messages").innerHTML = "";
    socket.emit("join_room",{room_id:roomId});
}

// ===== Отправка сообщений =====
document.getElementById("send").onclick = () => {
    const msgInput = document.getElementById("msg");
    const text = msgInput.value.trim();
    if(!text || !currentRoomId) return;
    const msg = {user:username, avatar:avatar, text:text, room_id:currentRoomId};
    socket.emit("chat_message", msg);
    msgInput.value="";
};

// ===== Получение сообщений =====
socket.on("chat_message", data => renderMessage(data));

// ===== Рендер сообщений =====
function renderMessage(data){
    if(data.room_id != currentRoomId) return;
    const messagesDiv = document.getElementById("messages");
    const div = document.createElement("div");
    div.className = "message " + (data.user===username?"me":"other");

    if(data.avatar){
        const img = document.createElement("img");
        img.src = data.avatar;
        img.className = "avatar";
        div.appendChild(img);
    }

    const content = document.createElement("div");
    content.innerHTML = `<b>${data.user}</b>: ${data.text} <span class="fav" data-id="${data.id}">⭐</span>`;
    div.appendChild(content);

    if(myFavorites.includes(data.id)) div.querySelector(".fav").classList.add("active");
    messagesDiv.appendChild(div);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

// ===== Избранное =====
document.getElementById("messages").addEventListener("click", e => {
    if(e.target.classList.contains("fav")){
        const id = e.target.dataset.id;
        socket.emit("toggle_favorite",{user:currentUserLogin, msg_id:id});
    }
});

function renderFavorites(){
    const div = document.getElementById("chats");
    div.innerHTML = "";
    fetch(`/favorites/${currentUserLogin}`)
    .then(res=>res.json())
    .then(favs=>{
        myFavorites = favs.map(m=>m.id);
        favs.forEach(msg=>{
            const d = document.createElement("div");
            d.className = "chat-item";
            d.innerHTML = `<b>${msg.user}:</b> ${msg.text}`;
            d.onclick = () => openRoom(msg.room_id, msg.user);
            div.appendChild(d);
        });
    });
}

// ===== Обновление избранного после toggle =====
socket.on("favorite_added", data => {
    myFavorites.push(data.msg_id);
    if(currentTab==="fav") renderFavorites();
});
socket.on("favorite_removed", data => {
    myFavorites = myFavorites.filter(id => id!==data.msg_id);
    if(currentTab==="fav") renderFavorites();
});
