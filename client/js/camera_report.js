/**
 * Sistema de Reportes de Cámaras
 * Detección facial continua y envío de reportes
 */

const API_URL = '/api';
let detectionIntervals = {};
let activeCameras = {};

// Conectar WebSocket para reportes en tiempo real
let socket = null;

function connectReportSocket() {
    socket = io();
    
    socket.on('connect', () => {
        console.log('WebSocket de reportes conectado');
    });
    
    socket.on('new_report', (data) => {
        console.log('Nuevo reporte recibido:', data);
        // Actualizar UI de reportes si existe la función
        if (typeof window.addReportEntry === 'function') {
            window.addReportEntry(data);
        }
    });
    
    socket.on('disconnect', () => {
        console.log('WebSocket desconectado, reconectando...');
        setTimeout(connectReportSocket, 3000);
    });
}

/**
 * Iniciar detección continua en una cámara
 * @param {number} cameraNumber - Número de cámara (1, 2, 3)
 * @param {HTMLVideoElement} videoElement - Elemento de video
 */
function startContinuousDetection(cameraNumber, videoElement) {
    if (detectionIntervals[cameraNumber]) {
        clearInterval(detectionIntervals[cameraNumber]);
    }
    
    const canvas = document.createElement('canvas');
    canvas.style.display = 'none';
    document.body.appendChild(canvas);
    
    detectionIntervals[cameraNumber] = setInterval(async () => {
        if (!videoElement || videoElement.videoWidth === 0) return;
        
        const context = canvas.getContext('2d');
        canvas.width = videoElement.videoWidth;
        canvas.height = videoElement.videoHeight;
        context.drawImage(videoElement, 0, 0, canvas.width, canvas.height);
        
        canvas.toBlob(async (blob) => {
            if (!blob) return;
            
            const formData = new FormData();
            formData.append('camera_number', cameraNumber);
            formData.append('image', blob, 'frame.jpg');
            
            try {
                const response = await fetch(`${API_URL}/camera/detect`, {
                    method: 'POST',
                    body: formData
                });
                const data = await response.json();
                
                if (data.success && data.detected && data.user) {
                    console.log(`[Cámara ${cameraNumber}] Detectado: ${data.user}`);
                    // Agregar al log local si existe la función
                    if (typeof window.addDetectionLog === 'function') {
                        window.addDetectionLog(cameraNumber, data.user);
                    }
                }
            } catch (err) {
                // Error silencioso
            }
        }, 'image/jpeg', 0.6);
    }, 2000); // Cada 2 segundos
}

/**
 * Detener detección continua en una cámara
 * @param {number} cameraNumber - Número de cámara
 */
function stopContinuousDetection(cameraNumber) {
    if (detectionIntervals[cameraNumber]) {
        clearInterval(detectionIntervals[cameraNumber]);
        detectionIntervals[cameraNumber] = null;
    }
}

/**
 * Obtener estado de todas las cámaras
 * @returns {Promise<Object>} Estado de cámaras
 */
async function getCamerasStatus() {
    try {
        const response = await fetch(`${API_URL}/camera_status_list`);
        const data = await response.json();
        return data;
    } catch (err) {
        console.error('Error obteniendo estado de cámaras:', err);
        return { success: false, cameras: {}, reports: [] };
    }
}

/**
 * Obtener reportes recientes
 * @param {number} limit - Número máximo de reportes
 * @returns {Promise<Array>} Lista de reportes
 */
async function getRecentReports(limit = 50) {
    try {
        const response = await fetch(`${API_URL}/camera_status_list`);
        const data = await response.json();
        if (data.success && data.reports) {
            return data.reports.slice(-limit);
        }
        return [];
    } catch (err) {
        console.error('Error obteniendo reportes:', err);
        return [];
    }
}

/**
 * Activar cámara (cuando un usuario con rol camaraX se conecta)
 * @param {string} username - Nombre del usuario
 */
async function activateCamera(username) {
    try {
        const response = await fetch(`${API_URL}/camera/activate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username })
        });
        const data = await response.json();
        if (data.success) {
            console.log('Cámara activada:', data.message);
        }
        return data;
    } catch (err) {
        console.error('Error activando cámara:', err);
        return { success: false };
    }
}

/**
 * Desactivar cámara (cuando un usuario con rol camaraX se desconecta)
 * @param {string} username - Nombre del usuario
 */
async function deactivateCamera(username) {
    try {
        const response = await fetch(`${API_URL}/camera/deactivate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username })
        });
        const data = await response.json();
        if (data.success) {
            console.log('Cámara desactivada:', data.message);
        }
        return data;
    } catch (err) {
        console.error('Error desactivando cámara:', err);
        return { success: false };
    }
}

// Exportar funciones para uso global
window.CameraReport = {
    startContinuousDetection,
    stopContinuousDetection,
    getCamerasStatus,
    getRecentReports,
    activateCamera,
    deactivateCamera,
    connectReportSocket
};

// Inicializar conexión WebSocket automáticamente
if (typeof window !== 'undefined') {
    connectReportSocket();
}

console.log('camera_report.js cargado - Sistema de reportes listo');
