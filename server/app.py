import os
import json
import logging
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

from config import Config
from models import db, User, FaceEncoding, AccessLog
from face_utils import get_face_encoding_from_image, compare_face_with_db

# Configurar logging
logging.basicConfig(filename=os.path.join(Config.LOG_FOLDER, 'app.log'),
                    level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)

# ============ SERVIR FRONTEND (para ngrok) ============
CLIENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../client')

@app.route('/')
def serve_frontend():
    """Sirve la página principal del frontend"""
    return send_from_directory(CLIENT_DIR, 'index.html')

@app.route('/<path:path>')
def serve_static_files(path):
    """Sirve archivos estáticos del frontend (CSS, JS, imágenes, etc.)"""
    return send_from_directory(CLIENT_DIR, path)
# ======================================================

db.init_app(app)

with app.app_context():
    db.create_all()
    logging.info("Base de datos inicializada")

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

        new_user = User(username=username, email=email, role='user')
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
            return jsonify({
                'success': True,
                'message': 'Acceso permitido',
                'user': user.to_dict() if user else {'id': user_id},
                'confidence': confidence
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

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
