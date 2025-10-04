from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, join_room, emit
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import time
import os

# ===== Создание приложения и SocketIO =====
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///messenger.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# ===== Онлайн пользователи =====
online = {}  # login -> sid

# ===== Модели =====
room_user = db.Table('room_user',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id')),
    db.Column('room_id', db.Integer, db.ForeignKey('room.id'))
)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    username = db.Column(db.String(50), nullable=False)
    avatar = db.Column(db.String(200), default="")

class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=True)
    is_group = db.Column(db.Boolean, default=False)
    members = db.relationship("User", secondary=room_user, backref="rooms")

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('room.id'), nullable=False)
    user_login = db.Column(db.String(50), nullable=False)
    avatar = db.Column(db.String(200), default="")
    text = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.Float, nullable=False)

class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_login = db.Column(db.String(50), nullable=False)
    message_id = db.Column(db.Integer, db.ForeignKey('message.id'), nullable=False)

with app.app_context():
    db.create_all()

# ===== Главная страница =====
@app.route("/")
def index():
    return render_template("index.html")

# ===== Регистрация =====
@socketio.on("register")
def handle_register(data):
    if User.query.filter_by(login=data["login"]).first():
        emit("register_failed", "Логин занят")
        return
    hashed_password = generate_password_hash(data["password"])
    new_user = User(
        login=data["login"],
        password=hashed_password,
        username=data["username"],
        avatar=data.get("avatar","")
    )
    db.session.add(new_user)
    db.session.commit()
    emit("register_success", {
        "username": data["username"],
        "avatar": data.get("avatar",""),
        "login": data["login"]
    })

# ===== Вход =====
@app.route("/login", methods=["POST"])
def login():
    data = request.json
    user = User.query.filter_by(login=data["login"]).first()
    if user:
        if check_password_hash(user.password, data["password"]) or user.password == data["password"]:
            if user.password == data["password"]:
                user.password = generate_password_hash(data["password"])
                db.session.commit()
            return jsonify({
                "success": True,
                "username": user.username,
                "avatar": user.avatar,
                "login": user.login
            })
    return jsonify({"success": False})

# ===== Все пользователи =====
@app.route("/all_users")
def all_users():
    users = User.query.all()
    return jsonify([{"login": u.login, "username": u.username, "avatar": u.avatar} for u in users])

# ===== Создание комнаты =====
@app.route("/create_room", methods=["POST"])
def create_room():
    data = request.json
    name = data.get("name")
    members_logins = data.get("members", [])
    is_group = data.get("is_group", False)

    room = Room(name=name, is_group=is_group)
    db.session.add(room)
    db.session.commit()

    for login in members_logins:
        user = User.query.filter_by(login=login).first()
        if user:
            room.members.append(user)
    db.session.commit()
    return jsonify({"success": True, "room_id": room.id, "name": room.name})

# ===== Получение комнат пользователя =====
@app.route("/my_rooms/<login>")
def my_rooms(login):
    user = User.query.filter_by(login=login).first()
    if not user:
        return jsonify([])
    rooms_data = []
    for room in user.rooms:
        last_msg = Message.query.filter_by(room_id=room.id).order_by(Message.timestamp.desc()).first()
        rooms_data.append({
            "id": room.id,
            "name": room.name if room.is_group else ",".join([u.username for u in room.members if u.login != login]),
            "is_group": room.is_group,
            "last_message": last_msg.text if last_msg else "",
            "last_timestamp": last_msg.timestamp if last_msg else None
        })
    return jsonify(rooms_data)

# ===== SocketIO: подключение к комнате =====
@socketio.on("join_room")
def join_room_event(data):
    room_id = data["room_id"]
    join_room(room_id)
    msgs = Message.query.filter_by(room_id=room_id).order_by(Message.timestamp).all()
    for m in msgs:
        emit("chat_message", {
            "id": m.id,
            "room_id": m.room_id,
            "user": m.user_login,
            "avatar": m.avatar,
            "text": m.text,
            "timestamp": m.timestamp
        })

# ===== SocketIO: отправка сообщений =====
@socketio.on("chat_message")
def handle_message(data):
    room_id = data.get("room_id")
    if not room_id:
        return
    msg = Message(
        room_id=room_id,
        user_login=data["user"],
        avatar=data.get("avatar",""),
        text=data.get("text",""),
        timestamp=time.time()
    )
    db.session.add(msg)
    db.session.commit()
    emit("chat_message", {
        "id": msg.id,
        "room_id": msg.room_id,
        "user": msg.user_login,
        "avatar": msg.avatar,
        "text": msg.text,
        "timestamp": msg.timestamp
    }, room=room_id)

# ===== SocketIO: избранное =====
@socketio.on("toggle_favorite")
def toggle_favorite(data):
    user_login = data["user"]
    msg_id = data["msg_id"]
    fav = Favorite.query.filter_by(user_login=user_login, message_id=msg_id).first()
    if fav:
        db.session.delete(fav)
        db.session.commit()
        emit("favorite_removed", {"msg_id": msg_id}, to=request.sid)
    else:
        new_fav = Favorite(user_login=user_login, message_id=msg_id)
        db.session.add(new_fav)
        db.session.commit()
        emit("favorite_added", {"msg_id": msg_id}, to=request.sid)

# ===== Онлайн =====
@socketio.on("login_socket")
def login_socket(data):
    login = data["login"]
    online[login] = request.sid
    emit("update_online", list(online.keys()), broadcast=True)

@socketio.on("disconnect")
def handle_disconnect():
    for login, sid in list(online.items()):
        if sid == request.sid:
            online.pop(login)
            break
    emit("update_online", list(online.keys()), broadcast=True)

# ===== Получить избранные =====
@app.route("/favorites/<login>")
def get_favorites(login):
    favs = Favorite.query.filter_by(user_login=login).all()
    message_ids = [f.message_id for f in favs]
    msgs = Message.query.filter(Message.id.in_(message_ids)).order_by(Message.timestamp).all()
    return jsonify([{
        "id": m.id,
        "room_id": m.room_id,
        "user": m.user_login,
        "avatar": m.avatar,
        "text": m.text,
        "timestamp": m.timestamp
    } for m in msgs])

# ===== Редактирование профиля =====
@app.route("/update_profile", methods=["POST"])
def update_profile():
    data = request.json
    user = User.query.filter_by(login=data["login"]).first()
    if not user:
        return jsonify({"success": False, "msg": "Пользователь не найден"})
    if data.get("username"): user.username = data["username"]
    if data.get("avatar"): user.avatar = data["avatar"]
    if data.get("password"): user.password = generate_password_hash(data["password"])
    db.session.commit()
    return jsonify({"success": True})

# ===== Запуск сервера =====
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    socketio.run(app, host="0.0.0.0", port=port, debug=True, allow_unsafe_werkzeug=True)
