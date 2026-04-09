from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    role = db.Column(db.String(50), default='noverificado')
    last_verified_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_camera_active = db.Column(db.Boolean, default=False)
    
    face_encoding = db.relationship('FaceEncoding', backref='user', uselist=False, cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'last_verified_at': self.last_verified_at.isoformat() if self.last_verified_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'has_face': self.face_encoding is not None,
            'is_camera_active': self.is_camera_active
        }

class FaceEncoding(db.Model):
    __tablename__ = 'face_encodings'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    encoding_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class AccessLog(db.Model):
    __tablename__ = 'access_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    success = db.Column(db.Boolean, default=False)
    confidence = db.Column(db.Float, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    ip_address = db.Column(db.String(45), nullable=True)
    
    user = db.relationship('User')

class CameraConfig(db.Model):
    __tablename__ = 'camera_configs'
    
    id = db.Column(db.Integer, primary_key=True)
    camera_number = db.Column(db.Integer, unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=False)
    last_seen = db.Column(db.DateTime, default=datetime.utcnow)
    device_info = db.Column(db.String(255), nullable=True)
    
    def to_dict(self):
        return {
            'camera_number': self.camera_number,
            'is_active': self.is_active,
            'last_seen': self.last_seen.isoformat() if self.last_seen else None
        }

class CameraReport(db.Model):
    __tablename__ = 'camera_reports'
    
    id = db.Column(db.Integer, primary_key=True)
    camera_number = db.Column(db.Integer, nullable=False)
    detected_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    detected_user_name = db.Column(db.String(80), nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'camera_number': self.camera_number,
            'detected_user_id': self.detected_user_id,
            'detected_user_name': self.detected_user_name,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None
        }
