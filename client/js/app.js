const API_URL = 'https://xyz2.ngrok-free.dev/api';  // La URL de la terminal B

// Elementos DOM - Verificar
const video = document.getElementById('video');
const captureBtn = document.getElementById('captureBtn');
const resultDiv = document.getElementById('result');

// Elementos DOM - Registrar
const regVideo = document.getElementById('regVideo');
const regCaptureBtn = document.getElementById('regCaptureBtn');
const registerBtn = document.getElementById('registerBtn');
const regResultDiv = document.getElementById('regResult');
const usernameInput = document.getElementById('username');
const emailInput = document.getElementById('email');

const canvas = document.getElementById('canvas');
let capturedImageBlob = null;

// Inicializar según la página
async function initCamera() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true });
        
        if (video) video.srcObject = stream;
        if (regVideo) regVideo.srcObject = stream;
        
        console.log('Cámara iniciada correctamente');
    } catch (err) {
        console.error('Error:', err);
        const errorMsg = 'Error: Permiso de cámara denegado. Asegúrate de permitir el acceso.';
        
        if (resultDiv) showMessage('error', errorMsg, 'result');
        if (regResultDiv) showMessage('error', errorMsg, 'regResult');
    }
}

function showMessage(type, text, targetId) {
    const target = targetId === 'result' ? resultDiv : regResultDiv;
    if (target) {
        target.innerHTML = `<div class="${type}">${text}</div>`;
    }
}

function captureImageFromVideo(videoElement) {
    return new Promise((resolve) => {
        const context = canvas.getContext('2d');
        canvas.width = videoElement.videoWidth;
        canvas.height = videoElement.videoHeight;
        context.drawImage(videoElement, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(resolve, 'image/jpeg', 1.0);
    });
}

// Eventos solo si existen los elementos
if (captureBtn) {
    captureBtn.addEventListener('click', async () => {
        captureBtn.disabled = true;
        showMessage('info', 'Procesando...', 'result');
        
        try {
            const blob = await captureImageFromVideo(video);
            const formData = new FormData();
            formData.append('image', blob, 'capture.jpg');
            
            const response = await fetch(`${API_URL}/verify`, {
                method: 'POST',
                body: formData
            });
            
            const data = await response.json();
            
            if (data.success) {
                showMessage('success', 
                    `✅ ¡ACCESO PERMITIDO!<br>
                    👤 Usuario: ${data.user?.username || 'Desconocido'}<br>
                    📊 Confianza: ${((1 - data.confidence) * 100).toFixed(1)}%`, 
                    'result');
            } else {
                showMessage('error', `❌ ${data.message}`, 'result');
            }
        } catch (err) {
            showMessage('error', `Error de conexión: ${err.message}`, 'result');
        } finally {
            captureBtn.disabled = false;
        }
    });
}

if (regCaptureBtn) {
    regCaptureBtn.addEventListener('click', async () => {
        try {
            showMessage('info', 'Capturando foto...', 'regResult');
            const blob = await captureImageFromVideo(regVideo);
            capturedImageBlob = blob;
            if (registerBtn) registerBtn.disabled = false;
            showMessage('success', '✅ Foto capturada. Completa el formulario y registra.', 'regResult');
        } catch (err) {
            showMessage('error', `Error: ${err.message}`, 'regResult');
        }
    });
}

if (document.getElementById('registerForm')) {
    document.getElementById('registerForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        if (!capturedImageBlob) {
            showMessage('error', 'Primero captura una foto', 'regResult');
            return;
        }
        
        const username = usernameInput.value.trim();
        if (!username) {
            showMessage('error', 'Nombre de usuario requerido', 'regResult');
            return;
        }
        
        if (registerBtn) registerBtn.disabled = true;
        showMessage('info', 'Registrando...', 'regResult');
        
        const formData = new FormData();
        formData.append('username', username);
        formData.append('email', emailInput.value.trim());
        formData.append('image', capturedImageBlob, 'register.jpg');
        
        try {
            const response = await fetch(`${API_URL}/register`, {
                method: 'POST',
                body: formData
            });
            
            const data = await response.json();
            
            if (data.success) {
                showMessage('success', 
                    `✅ ¡USUARIO REGISTRADO!<br>
                    ID: ${data.user_id}<br>
                    Ya puede usar el sistema para verificar acceso`, 
                    'regResult');
                usernameInput.value = '';
                emailInput.value = '';
                capturedImageBlob = null;
                if (registerBtn) registerBtn.disabled = true;
            } else {
                showMessage('error', `❌ ${data.message}`, 'regResult');
            }
        } catch (err) {
            showMessage('error', `Error de conexión: ${err.message}`, 'regResult');
        } finally {
            if (registerBtn) registerBtn.disabled = false;
        }
    });
}

// Iniciar cámara
initCamera();
