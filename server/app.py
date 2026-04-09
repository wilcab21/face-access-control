import os
import json
import logging
import base64
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from flask_socketio import SocketIO, emit, join_room, leave_room

from config import Config
from models import db, User, FaceEncoding, AccessLog, CameraConfig, CameraReport
from face_utils import get_face_encoding_from_image, compare_face_with_db

# Configurar logging
logging.basicConfig(filename=os.path.join(Config.LOG_FOLDER, 'app.log'),
                    level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# Diccionario para cooldown de detecciones
last_detection_cooldown = {}

# Directorio para reportes diarios
REPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'daily_reports')
os.makedirs(REPORTS_DIR, exist_ok=True)

# Archivo para reportes en tiempo real (persistente)
REALTIME_REPORT_FILE = os.path.join(REPORTS_DIR, 'realtime_reports.json')

def load_realtime_reports():
    """Cargar reportes en tiempo real desde archivo"""
    if os.path.exists(REALTIME_REPORT_FILE):
        try:
            with open(REALTIME_REPORT_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return []
    return []

def save_realtime_reports(reports):
    """Guardar reportes en tiempo real en archivo"""
    with open(REALTIME_REPORT_FILE, 'w', encoding='utf-8') as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)

def add_realtime_report(camera_number, detected_user_name, event_type='detection'):
    """Agregar un reporte al archivo persistente"""
    reports = load_realtime_reports()
    
    new_report = {
        'timestamp': datetime.now().isoformat(),
        'camera_number': camera_number,
        'detected_user_name': detected_user_name,
        'event_type': event_type
    }
    reports.append(new_report)
    
    # Mantener solo los últimos 500 reportes
    if len(reports) > 500:
        reports = reports[-500:]
    
    save_realtime_reports(reports)
    return new_report

def save_daily_report(camera_number, detected_user_name, event_type='detection'):
    """Guardar reporte en archivo por fecha"""
    today = datetime.now().strftime('%Y_%m_%d')
    report_file = os.path.join(REPORTS_DIR, f'reporte_{today}.json')
    
    reports = []
    if os.path.exists(report_file):
        try:
            with open(report_file, 'r', encoding='utf-8') as f:
                reports = json.load(f)
        except:
            reports = []
    
    new_report = {
        'timestamp': datetime.now().isoformat(),
        'camera_number': camera_number,
        'detected_user_name': detected_user_name,
        'event_type': event_type
    }
    reports.append(new_report)
    
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)
    
    return True

# ============ SERVIR FRONTEND ============
CLIENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../client')

@app.route('/')
def serve_frontend():
    return send_from_directory(CLIENT_DIR, 'index.html')

@app.route('/<path:path>')
def serve_static_files(path):
    return send_from_directory(CLIENT_DIR, path)
# =========================================

db.init_app(app)

with app.app_context():
    db.create_all()
    logging.info("Base de datos inicializada")
    
    for cam_role in ['camara1', 'camara2', 'camara3']:
        users_with_role = User.query.filter_by(role=cam_role).all()
        if len(users_with_role) > 1:
            for user in users_with_role[1:]:
                user.role = 'noverificado'
                db.session.commit()

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'message': 'Face Access API running'})

@app.route('/api/register', methods=['POST'])
def register_user():
    try:
        username = request.form.get('username')
        email = request.form.get('email', '')

        if not username:
            return jsonify({'success': False, 'message': 'Username requerido'}), 400

        if 'image' not in request.files:
            return jsonify({'success': False, 'message': 'Imagen requerida'}), 400

        file = request.files['image']

        encoding_list, error = get_face_encoding_from_image(file)

        if error:
            return jsonify({'success': False, 'message': error}), 400

        new_user = User(username=username, email=email, role='noverificado')
        db.session.add(new_user)
        db.session.flush()

        face_encoding = FaceEncoding(
            user_id=new_user.id,
            encoding_json=json.dumps(encoding_list)
        )
        db.session.add(face_encoding)
        db.session.commit()

        logging.info(f"Usuario registrado: {username}")
        return jsonify({'success': True, 'message': 'Usuario registrado exitosamente', 'user_id': new_user.id})

    except Exception as e:
        db.session.rollback()
        logging.error(f"Error en registro: {str(e)}")
        return jsonify({'success': False, 'message': f'Error interno: {str(e)}'}), 500

@app.route('/api/verify', methods=['POST'])
def verify_face():
    try:
        if 'image' not in request.files:
            return jsonify({'success': False, 'message': 'Imagen requerida'}), 400

        file = request.files['image']
        ip = request.remote_addr

        unknown_encoding_list, error = get_face_encoding_from_image(file)

        if error:
            log = AccessLog(success=False, ip_address=ip)
            db.session.add(log)
            db.session.commit()
            return jsonify({'success': False, 'message': error}), 400

        known_encodings = db.session.query(
            FaceEncoding.user_id,
            FaceEncoding.encoding_json
        ).all()

        known_list = [{'user_id': enc.user_id, 'encoding_json': enc.encoding_json}
                     for enc in known_encodings]

        if not known_list:
            return jsonify({'success': False, 'message': 'No hay usuarios registrados'}), 404

        match_found, user_id, confidence = compare_face_with_db(
            json.dumps(unknown_encoding_list),
            known_list,
            tolerance=app.config['FACE_RECOGNITION_TOLERANCE']
        )

        log = AccessLog(
            user_id=user_id if match_found else None,
            success=match_found,
            confidence=confidence,
            ip_address=ip
        )
        db.session.add(log)
        db.session.commit()

        if match_found:
            user = db.session.get(User, user_id)
            
            user.last_verified_at = datetime.now()
            db.session.commit()
            
            # Guardar en reportes
            save_daily_report(None, user.username, 'login')
            add_realtime_report(None, user.username, 'login')
            
            socketio.emit('user_login', {
                'username': user.username,
                'timestamp': datetime.now().strftime('%H:%M:%S')
            })
            
            user_dict = user.to_dict()
            
            return jsonify({
                'success': True,
                'message': 'Acceso permitido',
                'user': user_dict,
                'confidence': confidence,
                'role': user.role if user else 'noverificado'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Acceso denegado - Rostro no reconocido',
                'confidence': confidence
            })

    except Exception as e:
        db.session.rollback()
        logging.error(f"Error en verificación: {str(e)}")
        return jsonify({'success': False, 'message': f'Error interno: {str(e)}'}), 500

@app.route('/api/users', methods=['GET'])
def list_users():
    users = User.query.all()
    return jsonify({'success': True, 'users': [u.to_dict() for u in users]})

# ============ ENDPOINTS PARA ADMINISTRACIÓN ============

@app.route('/api/admin/users', methods=['GET'])
def admin_list_users():
    users = User.query.all()
    return jsonify({
        'success': True,
        'users': [u.to_dict() for u in users]
    })

@app.route('/api/admin/change-role', methods=['POST'])
def admin_change_role():
    data = request.get_json()
    user_id = data.get('user_id')
    new_role = data.get('role')
    
    if not user_id or new_role not in ['administrador', 'verificado', 'noverificado', 'camara1', 'camara2', 'camara3']:
        return jsonify({'success': False, 'message': 'Datos inválidos'}), 400
    
    if new_role in ['camara1', 'camara2', 'camara3']:
        existing = User.query.filter_by(role=new_role).first()
        if existing and existing.id != user_id:
            return jsonify({'success': False, 'message': f'Ya existe un usuario con el rol {new_role}. Solo se permite uno.'}), 409
    
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'success': False, 'message': 'Usuario no encontrado'}), 404
    
    user.role = new_role
    db.session.commit()
    
    logging.info(f"Rol de usuario {user.username} cambiado a {new_role}")
    return jsonify({'success': True, 'message': f'Rol actualizado a {new_role}'})

@app.route('/api/logout', methods=['POST'])
def user_logout():
    data = request.get_json()
    username = data.get('username')
    
    if username:
        save_daily_report(None, username, 'logout')
        add_realtime_report(None, username, 'logout')
        socketio.emit('user_logout', {
            'username': username,
            'timestamp': datetime.now().strftime('%H:%M:%S')
        })
    
    return jsonify({'success': True, 'message': 'Logout registrado'})

@app.route('/api/admin/clear_cooldown', methods=['POST'])
def clear_cooldown():
    global last_detection_cooldown
    last_detection_cooldown = {}
    return jsonify({'success': True, 'message': 'Cooldown limpiado'})

# ============ ENDPOINTS PARA CÁMARAS Y REPORTES ============

@app.route('/api/camera/activate', methods=['POST'])
def camera_activate():
    data = request.get_json()
    username = data.get('username')
    
    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({'success': False, 'message': 'Usuario no encontrado'}), 404
    
    if user.role not in ['camara1', 'camara2', 'camara3']:
        return jsonify({'success': False, 'message': 'Usuario no tiene rol de cámara'}), 400
    
    user.is_camera_active = True
    db.session.commit()
    
    camera_number = int(user.role[-1])
    socketio.emit('camera_status_change', {'camera_number': camera_number, 'is_active': True})
    
    return jsonify({'success': True, 'message': f'Cámara {camera_number} activada'})

@app.route('/api/camera/deactivate', methods=['POST'])
def camera_deactivate():
    data = request.get_json()
    username = data.get('username')
    
    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({'success': False, 'message': 'Usuario no encontrado'}), 404
    
    camera_number = int(user.role[-1]) if user.role in ['camara1', 'camara2', 'camara3'] else None
    
    user.is_camera_active = False
    db.session.commit()
    
    if camera_number:
        socketio.emit('camera_status_change', {'camera_number': camera_number, 'is_active': False})
    
    save_daily_report(None, user.username, 'logout')
    add_realtime_report(None, user.username, 'logout')
    socketio.emit('user_logout', {
        'username': user.username,
        'timestamp': datetime.now().strftime('%H:%M:%S')
    })
    
    return jsonify({'success': True, 'message': 'Cámara desactivada'})

@app.route('/api/camera/detect', methods=['POST'])
def camera_detect():
    try:
        camera_number = request.form.get('camera_number')
        if not camera_number:
            return jsonify({'success': False, 'message': 'Número de cámara requerido'}), 400
        
        if 'image' not in request.files:
            return jsonify({'success': False, 'message': 'Imagen requerida'}), 400
        
        file = request.files['image']
        
        encoding_list, error = get_face_encoding_from_image(file)
        
        if error:
            return jsonify({'success': False, 'message': error}), 400
        
        known_encodings = db.session.query(
            FaceEncoding.user_id,
            FaceEncoding.encoding_json
        ).all()
        
        known_list = [{'user_id': enc.user_id, 'encoding_json': enc.encoding_json}
                     for enc in known_encodings]
        
        match_found, user_id, confidence = compare_face_with_db(
            json.dumps(encoding_list),
            known_list,
            tolerance=0.6
        )
        
        if match_found:
            user = db.session.get(User, user_id)
            if user:
                cooldown_key = f"{user.id}_{camera_number}"
                last_time = last_detection_cooldown.get(cooldown_key)
                
                if last_time and (datetime.now() - last_time) < timedelta(minutes=1):
                    return jsonify({
                        'success': True,
                        'detected': True,
                        'user': user.username,
                        'cooldown': True,
                        'message': f'Usuario {user.username} detectado pero en cooldown'
                    })
                
                last_detection_cooldown[cooldown_key] = datetime.now()
                
                # Guardar en BD
                report = CameraReport(
                    camera_number=int(camera_number),
                    detected_user_id=user.id,
                    detected_user_name=user.username,
                    timestamp=datetime.now()
                )
                db.session.add(report)
                db.session.commit()
                
                # Guardar en archivos
                save_daily_report(int(camera_number), user.username, 'detection')
                new_report = add_realtime_report(int(camera_number), user.username, 'detection')
                
                socketio.emit('new_report', {
                    'camera_number': int(camera_number),
                    'detected_user_name': user.username,
                    'timestamp': datetime.now().strftime('%H:%M:%S')
                })
                
                return jsonify({
                    'success': True,
                    'detected': True,
                    'user': user.username,
                    'message': f'Usuario {user.username} detectado'
                })
        
        return jsonify({'success': True, 'detected': False, 'message': 'No se detectó ningún usuario conocido'})
    
    except Exception as e:
        logging.error(f"Error en camera_detect: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/camera/status_list', methods=['GET'])
def camera_status_list():
    camera_status = {}
    for i in range(1, 4):
        user_with_role = User.query.filter_by(role=f'camara{i}', is_camera_active=True).first()
        camera_status[f'camera_{i}'] = {
            'camera_number': i,
            'is_active': user_with_role is not None,
            'active_user': user_with_role.username if user_with_role else None
        }
    
    # Cargar reportes persistentes del archivo
    persistent_reports = load_realtime_reports()
    
    # También cargar de BD para respaldo
    bd_reports = CameraReport.query.order_by(CameraReport.timestamp.desc()).limit(50).all()
    bd_reports_list = [r.to_dict() for r in bd_reports[::-1]]
    
    # Combinar y eliminar duplicados (usar los de archivo como fuente principal)
    all_reports = persistent_reports if persistent_reports else bd_reports_list
    
    return jsonify({
        'success': True,
        'cameras': camera_status,
        'reports': all_reports
    })

@app.route('/api/reports/daily', methods=['GET'])
def get_daily_reports():
    date_str = request.args.get('date')
    
    if not date_str:
        date_str = datetime.now().strftime('%Y_%m_%d')
    
    report_file = os.path.join(REPORTS_DIR, f'reporte_{date_str}.json')
    
    if os.path.exists(report_file):
        try:
            with open(report_file, 'r', encoding='utf-8') as f:
                reports = json.load(f)
            return jsonify({'success': True, 'reports': reports, 'date': date_str})
        except:
            return jsonify({'success': True, 'reports': [], 'date': date_str})
    else:
        return jsonify({'success': True, 'reports': [], 'date': date_str})

@app.route('/api/reports/all', methods=['GET'])
def get_all_reports():
    """Obtener todos los reportes persistentes"""
    reports = load_realtime_reports()
    return jsonify({'success': True, 'reports': reports})

# ============ WEBSOCKET EVENTOS ============

@socketio.on('connect')
def handle_connect():
    print(f"Cliente conectado: {request.sid}")

@socketio.on('disconnect')
def handle_disconnect():
    print(f"Cliente desconectado: {request.sid}")
    
    for user in User.query.filter_by(is_camera_active=True).all():
        if user.role in ['camara1', 'camara2', 'camara3']:
            user.is_camera_active = False
            db.session.commit()
            camera_number = int(user.role[-1])
            socketio.emit('camera_status_change', {'camera_number': camera_number, 'is_active': False})
            print(f"🗑️ Cámara {camera_number} liberada por desconexión")

# =========================================================

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
