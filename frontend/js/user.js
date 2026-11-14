/* ============================================
   INVARIANT FACE RECOGNITION SYSTEM
   USER PANEL
   ============================================ */

const USER_API_URL = "http://127.0.0.1:8000";
const USER_TOKEN_KEY = "invariantFaceToken";

// DOM elements
const userRegistrationForm =
    document.getElementById("registrationForm");

const userNameInput =
    document.getElementById("personName");

const userRegistrationMessage =
    document.getElementById("registrationMessage");

const userRegistrationVideo =
    document.getElementById("registrationVideo");

const userRegistrationCanvas =
    document.getElementById("registrationCanvas");

const userCaptureStatus =
    document.getElementById("captureStatus");

const userSampleCount =
    document.getElementById("sampleCount");

const userCameraFeed =
    document.getElementById("cameraFeed");

const userCameraPlaceholder =
    document.getElementById("cameraPlaceholder");

const userStartButton =
    document.getElementById("startRecognition");

const userStopButton =
    document.getElementById("stopRecognition");

const userClearButton =
    document.getElementById("clearRecognition");

const userAppMessage =
    document.getElementById("appMessage");

const userRecognitionStatus =
    document.getElementById("recognitionStatus");

const userRecognizedName =
    document.getElementById("recognizedName");

const userSimilarityScore =
    document.getElementById("similarityScore");

const userLivenessStatus =
    document.getElementById("livenessStatus");

// State
let userSamples = [];
let userRegistrationStream = null;
let userRegistrationBusy = false;

let userRecognitionActive = false;
let userStatusInterval = null;
let userReconnectTimer = null;
let userReconnectAttempts = 0;

const USER_MAX_RECONNECTS = 5;

// Helpers
function userGetToken() {
    return localStorage.getItem(USER_TOKEN_KEY);
}

function userShowMessage(element, text, isError = false) {
    if (!element) return;

    element.textContent = text;
    element.style.color = isError ? "#dc2626" : "#15803d";
}

async function userReadResponse(response) {
    const text = await response.text();

    if (!text) return {};

    try {
        return JSON.parse(text);
    } catch {
        return { detail: text };
    }
}

function userErrorMessage(data, fallback) {
    if (typeof data?.detail === "string") {
        return data.detail;
    }

    if (Array.isArray(data?.detail)) {
        return data.detail
            .map(item => item.msg || JSON.stringify(item))
            .join(", ");
    }

    return data?.message || fallback;
}

// Check authentication before using the user panel.
// app.js remains responsible for login and role-based redirects.
if (!userGetToken()) {
    window.location.replace("index.html");
} else {
    // Admins must never stay on the user panel.
    fetch(`${USER_API_URL}/api/auth/me`, {
        headers: { Authorization: `Bearer ${userGetToken()}` }
    })
        .then(response => (response.ok ? response.json() : null))
        .then(data => {
            const role = String(data?.user?.role || "")
                .trim()
                .toUpperCase();

            if (role === "ADMIN") {
                window.location.replace("admin-dashboard.html");
            }
        })
        .catch(() => {});
}

// ============================================
// 1. FACE REGISTRATION
// ============================================

if (userRegistrationForm) {
    userRegistrationForm.addEventListener("submit", async event => {
        event.preventDefault();

        if (userRegistrationBusy) return;

        const token = userGetToken();
        const name = userNameInput?.value.trim();

        if (!token) {
            window.location.replace("index.html");
            return;
        }

        if (!name) {
            userShowMessage(
                userRegistrationMessage,
                "Please enter your name.",
                true
            );
            return;
        }

        if (!userRegistrationVideo || !userRegistrationCanvas) {
            userShowMessage(
                userRegistrationMessage,
                "Registration video elements are missing.",
                true
            );
            return;
        }

        userRegistrationBusy = true;
        userSamples = [];

        if (userSampleCount) {
            userSampleCount.textContent = "0 / 5";
        }

        document.querySelectorAll(".sample-slot").forEach(slot => {
            slot.textContent = "📷";
            slot.style.color = "";
        });

        userShowMessage(
            userRegistrationMessage,
            "Preparing registration camera..."
        );

        try {
            // Stop recognition before opening registration camera.
            await userStopCamera();

            if (!navigator.mediaDevices?.getUserMedia) {
                throw new Error(
                    "Camera access requires localhost or HTTPS."
                );
            }

            userRegistrationStream =
                await navigator.mediaDevices.getUserMedia({
                    video: {
                        width: { ideal: 640 },
                        height: { ideal: 480 }
                    },
                    audio: false
                });

            userRegistrationVideo.srcObject =
                userRegistrationStream;

            userRegistrationVideo.style.display = "block";

            await userRegistrationVideo.play();

            if (!userRegistrationVideo.videoWidth) {
                await new Promise((resolve, reject) => {
                    const timeout = setTimeout(() => {
                        reject(
                            new Error("Registration video did not start.")
                        );
                    }, 5000);

                    userRegistrationVideo.addEventListener(
                        "loadeddata",
                        () => {
                            clearTimeout(timeout);
                            resolve();
                        },
                        { once: true }
                    );
                });
            }

            // Capture exactly five images.
            for (let i = 0; i < 5; i++) {
                if (userCaptureStatus) {
                    userCaptureStatus.textContent =
                        `Capturing image ${i + 1} of 5. Look at the camera and adjust your head slightly.`;
                }

                await new Promise(resolve =>
                    setTimeout(resolve, 1800)
                );

                if (!userRegistrationStream?.active) {
                    throw new Error(
                        "Registration camera was stopped."
                    );
                }

                userRegistrationCanvas.width =
                    userRegistrationVideo.videoWidth;

                userRegistrationCanvas.height =
                    userRegistrationVideo.videoHeight;

                const context =
                    userRegistrationCanvas.getContext("2d");

                if (!context) {
                    throw new Error("Unable to capture image.");
                }

                context.drawImage(
                    userRegistrationVideo,
                    0,
                    0,
                    userRegistrationCanvas.width,
                    userRegistrationCanvas.height
                );

                userSamples.push(
                    userRegistrationCanvas.toDataURL(
                        "image/jpeg",
                        0.9
                    )
                );

                if (userSampleCount) {
                    userSampleCount.textContent =
                        `${userSamples.length} / 5`;
                }

                const slots =
                    document.querySelectorAll(".sample-slot");

                if (slots[i]) {
                    slots[i].textContent = "✓";
                    slots[i].style.color = "green";
                }
            }

            if (userCaptureStatus) {
                userCaptureStatus.textContent =
                    "Images captured. Registering face...";
            }

            userShowMessage(
                userRegistrationMessage,
                "Sending images to the backend..."
            );

            const response = await fetch(
                `${USER_API_URL}/api/register`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Authorization: `Bearer ${token}`
                    },
                    body: JSON.stringify({
                        name,
                        images: userSamples.map(
                            image => image.split(",")[1]
                        )
                    })
                }
            );

            const result = await userReadResponse(response);

            if (response.status === 401) {
                localStorage.removeItem(USER_TOKEN_KEY);
                window.location.replace("index.html");
                return;
            }

            if (!response.ok) {
                throw new Error(
                    userErrorMessage(
                        result,
                        `Face registration failed: HTTP ${response.status}`
                    )
                );
            }

            userShowMessage(
                userRegistrationMessage,
                `Face registered successfully for ${result.name || name}.`
            );

            if (userCaptureStatus) {
                userCaptureStatus.textContent =
                    "Face registration completed successfully.";
            }

        } catch (error) {
            console.error("User face registration failed:", error);

            userShowMessage(
                userRegistrationMessage,
                error.message || "Face registration failed.",
                true
            );

            if (userCaptureStatus) {
                userCaptureStatus.textContent =
                    "Registration failed. Check the message above.";
            }

        } finally {
            if (userRegistrationStream) {
                userRegistrationStream.getTracks().forEach(
                    track => track.stop()
                );
                userRegistrationStream = null;
            }

            userRegistrationVideo.srcObject = null;
            userRegistrationVideo.style.display = "none";
            userRegistrationBusy = false;
        }
    });
}

// ============================================
// 2. LIVE RECOGNITION STATUS
// ============================================

async function userUpdateRecognitionStatus() {
    try {
        const response = await fetch(
            `${USER_API_URL}/api/camera/status`
        );

        if (!response.ok) {
            throw new Error(
                `Status request failed: HTTP ${response.status}`
            );
        }

        const data = await userReadResponse(response);

        if (userRecognitionStatus) {
            userRecognitionStatus.textContent =
                data.recognition_status ??
                data.status ??
                "Waiting for recognition";
        }

        if (userRecognizedName) {
            userRecognizedName.textContent =
                data.name ?? data.recognized_name ?? "—";
        }

        if (userSimilarityScore) {
            const similarity =
                data.similarity ?? data.similarity_score;

            userSimilarityScore.textContent =
                similarity == null
                    ? "—"
                    : `${(Number(similarity) * 100).toFixed(2)}%`;
        }

        if (userLivenessStatus) {
            userLivenessStatus.textContent =
                data.liveness_status ?? "Not verified";
        }

    } catch (error) {
        console.error("Recognition status error:", error);
    }
}

function userStartStatusPolling() {
    userUpdateRecognitionStatus();

    if (userStatusInterval === null) {
        userStatusInterval = setInterval(
            userUpdateRecognitionStatus,
            500
        );
    }
}

function userStopStatusPolling() {
    if (userStatusInterval !== null) {
        clearInterval(userStatusInterval);
        userStatusInterval = null;
    }
}

// ============================================
// 3. CAMERA STREAM
// ============================================

function userConnectCameraStream() {
    if (!userCameraFeed || !userRecognitionActive) return;

    userCameraFeed.onerror = () => {
        if (!userRecognitionActive) return;

        if (userReconnectAttempts >= USER_MAX_RECONNECTS) {
            userShowMessage(
                userAppMessage,
                "Camera stream disconnected. Press Start Recognition to retry.",
                true
            );
            return;
        }

        userReconnectAttempts++;

        userShowMessage(
            userAppMessage,
            `Reconnecting camera (${userReconnectAttempts}/${USER_MAX_RECONNECTS})...`
        );

        clearTimeout(userReconnectTimer);

        userReconnectTimer = setTimeout(() => {
            if (userRecognitionActive) {
                userCameraFeed.src =
                    `${USER_API_URL}/api/camera/stream?t=${Date.now()}`;
            }
        }, 1000);
    };

    userCameraFeed.onload = () => {
        userReconnectAttempts = 0;
    };

    userCameraFeed.style.display = "block";
    userCameraFeed.src =
        `${USER_API_URL}/api/camera/stream?t=${Date.now()}`;
}

async function userStartCamera() {
    try {
        const response = await fetch(
            `${USER_API_URL}/api/camera/start`,
            { method: "POST" }
        );

        const data = await userReadResponse(response);

        if (!response.ok) {
            throw new Error(
                userErrorMessage(data, "Could not start recognition.")
            );
        }

        userRecognitionActive = true;
        userReconnectAttempts = 0;

        if (userCameraPlaceholder) {
            userCameraPlaceholder.style.display = "none";
        }

        userConnectCameraStream();
        userStartStatusPolling();

        userShowMessage(
            userAppMessage,
            "Recognition camera started."
        );

    } catch (error) {
        console.error("Recognition camera start failed:", error);

        if (userCameraPlaceholder) {
            userCameraPlaceholder.textContent = error.message;
            userCameraPlaceholder.style.display = "block";
        }

        userShowMessage(
            userAppMessage,
            `Camera error: ${error.message}`,
            true
        );
    }
}

async function userStopCamera() {
    userRecognitionActive = false;

    clearTimeout(userReconnectTimer);
    userStopStatusPolling();

    if (userCameraFeed) {
        userCameraFeed.onerror = null;
        userCameraFeed.onload = null;
        userCameraFeed.removeAttribute("src");
        userCameraFeed.style.display = "none";
    }

    if (userCameraPlaceholder) {
        userCameraPlaceholder.style.display = "block";
        userCameraPlaceholder.textContent = "Camera is stopped";
    }

    try {
        const response = await fetch(
            `${USER_API_URL}/api/camera/stop`,
            { method: "POST" }
        );

        if (!response.ok) {
            console.warn(
                "Camera stop endpoint returned:",
                response.status
            );
        }
    } catch (error) {
        console.error("Camera stop request failed:", error);
    }
}

// Button handlers
if (userStartButton) {
    userStartButton.addEventListener("click", async () => {
        userShowMessage(
            userAppMessage,
            "Starting recognition camera..."
        );

        await userStartCamera();
    });
}

if (userStopButton) {
    userStopButton.addEventListener("click", async () => {
        await userStopCamera();

        userShowMessage(
            userAppMessage,
            "Recognition camera stopped."
        );
    });
}

if (userClearButton) {
    userClearButton.addEventListener("click", () => {
        if (userRecognitionStatus) {
            userRecognitionStatus.textContent =
                "Waiting for recognition";
        }

        if (userRecognizedName) {
            userRecognizedName.textContent = "—";
        }

        if (userSimilarityScore) {
            userSimilarityScore.textContent = "—";
        }

        if (userLivenessStatus) {
            userLivenessStatus.textContent = "Not verified";
        }

        userShowMessage(
            userAppMessage,
            "Recognition display cleared."
        );
    });
}

// ============================================
// 4. USER PANEL CLEANUP
// ============================================

window.addEventListener("pagehide", () => {
    userStopStatusPolling();

    clearTimeout(userReconnectTimer);

    if (userRegistrationStream) {
        userRegistrationStream.getTracks().forEach(
            track => track.stop()
        );
        userRegistrationStream = null;
    }
});

console.log("User panel JavaScript loaded.");