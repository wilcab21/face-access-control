import face_recognition
import numpy as np
import json
import logging
from PIL import Image
import io

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_face_encoding_from_image(image_file):
    try:
        image = face_recognition.load_image_file(image_file)
        face_locations = face_recognition.face_locations(image)
        
        if len(face_locations) == 0:
            return None, "No se detectó ningún rostro"
        
        if len(face_locations) > 1:
            return None, "Múltiples rostros detectados"
        
        face_encodings = face_recognition.face_encodings(image, face_locations)
        
        if len(face_encodings) == 0:
            return None, "No se pudo generar encoding facial"
        
        return face_encodings[0].tolist(), None
    
    except Exception as e:
        logger.error(f"Error: {str(e)}")
        return None, f"Error interno: {str(e)}"

def compare_face_with_db(unknown_encoding_json, known_encodings_list, tolerance=0.6):
    try:
        unknown_encoding = np.array(json.loads(unknown_encoding_json))
        
        best_match = None
        min_distance = float('inf')
        
        for known_item in known_encodings_list:
            known_encoding = np.array(json.loads(known_item['encoding_json']))
            distance = np.linalg.norm(unknown_encoding - known_encoding)
            
            if distance < min_distance:
                min_distance = distance
                best_match = known_item
        
        if best_match and min_distance <= tolerance:
            return True, best_match['user_id'], min_distance
        else:
            return False, None, min_distance
    
    except Exception as e:
        logger.error(f"Error en comparación: {str(e)}")
        return False, None, 1.0
