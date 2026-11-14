
/* ============================================
   INVARIANT FACE RECOGNITION SYSTEM
   Password + Face + Liveness Authentication
   ============================================ */

const API_BASE_URL = "http://127.0.0.1:8000";
const TOKEN_KEY = "invariantFaceToken";

// ============================================
// 1. DOM ELEMENTS
// ============================================

const authScreen = document.getElementById("authScreen");
const dashboardScreen = document.getElementById("dashboardScreen");

const loginForm = document.getElementById("loginForm");
const accountForm = document.getElementById("accountForm");
const forgotPasswordForm = document.getElementById("forgotPasswordForm");
const resetPasswordForm = document.getElementById("resetPasswordForm");

const showLoginButton = document.getElementById("showLogin");
const showRegisterButton = document.getElementById("showRegister");
const showForgotPasswordLink = document.getElementById("showForgotPassword");

const loginMessage = document.getElementById("loginMessage");
const accountMessage = document.getElementById("accountMessage");
const forgotMessage = document.getElementById("forgotMessage");
const resetMessage = document.getElementById("resetMessage");

const logoutButton = document.getElementById("logoutButton");

const startButton = document.getElementById("startRecognition");
const stopButton = document.getElementById("stopRecognition");
const clearButton = document.getElementById("clearRecognition");

const message = document.getElementById("appMessage");
const cameraFeed = document.getElementById("cameraFeed");
const cameraPlaceholder = document.getElementById("cameraPlaceholder");

const recognitionStatusElement =
    document.getElementById("recognitionStatus");

const recognizedNameElement =
    document.getElementById("recognizedName");

const similarityScoreElement =
    document.getElementById("similarityScore");

const livenessStatusElement =
    document.getElementById("livenessStatus");

const registrationForm =
    document.getElementById("registrationForm");

const personNameInput =
    document.getElementById("personName");

const registrationMessage =
    document.getElementById("registrationMessage");

const registrationVideo =
    document.getElementById("registrationVideo");

const registrationCanvas =
    document.getElementById("registrationCanvas");

const captureStatus =
    document.getElementById("captureStatus");

const sampleCountElement =
    document.getElementById("sampleCount");

// Signup camera elements
const signupVideo = document.getElementById("signupVideo");
const signupCanvas = document.getElementById("signupCanvas");

const startSignupCameraButton =
    document.getElementById("startSignupCamera");

const captureSignupFaceButton =
    document.getElementById("captureSignupFace");

const stopSignupCameraButton =
    document.getElementById("stopSignupCamera");

const resetSignupSamplesButton =
    document.getElementById("resetSignupSamples");

const signupCaptureStatus =
    document.getElementById("signupCaptureStatus");

const signupSampleCount =
    document.getElementById("signupSampleCount");

const signupSubmitButton =
    document.getElementById("signupSubmitButton");

const signupSampleGrid =
    document.getElementById("signupSampleGrid");


// ============================================
// 2. APPLICATION STATE
// ============================================

let registrationSamples = [];
let registrationStream = null;
let registrationInProgress = false;

let signupStream = null;
let signupSamples = [];
let signupCameraStarting = false;
let signupSubmitting = false;

let recognitionActive = false;
let statusPollingInterval = null;
let reconnectTimer = null;
let reconnectAttempts = 0;

let faceChallengeToken = null;
let faceVerificationActive = false;
let faceVerificationTimer = null;
let faceVerificationImage = null;

let faceVerificationInProgress = false;

let resetEmail = "";

const MAX_RECONNECT_ATTEMPTS = 5;
const FACE_POLL_INTERVAL = 500;


// ============================================
// 3. GENERAL HELPERS
// ============================================

function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

function getCurrentPage() {
    const page = window.location.pathname
        .split("/")
        .pop()
        .toLowerCase();

    return page || "index.html";
}

function showMessage(element, text, isError = false) {
    if (!element) return;

    element.textContent = text;
    element.style.color = isError ? "#dc2626" : "#15803d";
}

async function readResponse(response) {
    const text = await response.text();

    if (!text) return {};

    try {
        return JSON.parse(text);
    } catch {
        return { detail: text };
    }
}

function getErrorMessage(data, fallback) {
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

async function postJSON(endpoint, body, token = null) {
    const headers = {
        "Content-Type": "application/json"
    };

    if (token) {
        headers.Authorization = `Bearer ${token}`;
    }

    const response = await fetch(
        `${API_BASE_URL}${endpoint}`,
        {
            method: "POST",
            headers,
            body: JSON.stringify(body)
        }
    );

    const data = await readResponse(response);

    if (!response.ok) {
        throw new Error(
            getErrorMessage(
                data,
                `Request failed: HTTP ${response.status}`
            )
        );
    }

    return data;
}

function redirectToLogin() {
    localStorage.removeItem(TOKEN_KEY);

    if (getCurrentPage() !== "index.html") {
        window.location.replace("index.html");
        return;
    }

    if (authScreen) authScreen.style.display = "flex";
    if (dashboardScreen) dashboardScreen.style.display = "none";
}

async function authorizedFetch(url, options = {}) {
    const token = getToken();

    if (!token) {
        redirectToLogin();
        throw new Error("Please log in first.");
    }

    const headers = {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`
    };

    const response = await fetch(url, {
        ...options,
        headers
    });

    if (response.status === 401) {
        redirectToLogin();

        throw new Error(
            "Your session has expired. Please log in again."
        );
    }

    return response;
}

function showAuthMessage(message, type = "success") {
    let messageBox = document.getElementById("authMessage");

    if (!messageBox) {
        messageBox = document.createElement("div");
        messageBox.id = "authMessage";

        const authCard = document.querySelector(".auth-card");

        if (authCard) {
            authCard.prepend(messageBox);
        }
    }

    if (!messageBox) return;

    messageBox.textContent = message;
    messageBox.style.padding = "14px";
    messageBox.style.marginBottom = "18px";
    messageBox.style.borderRadius = "8px";
    messageBox.style.textAlign = "center";

    if (type === "success") {
        messageBox.style.backgroundColor = "#dcfce7";
        messageBox.style.color = "#166534";
        messageBox.style.border = "1px solid #86efac";
    } else {
        messageBox.style.backgroundColor = "#fee2e2";
        messageBox.style.color = "#991b1b";
        messageBox.style.border = "1px solid #fca5a5";
    }
}


// ============================================
// 4. USER SUCCESS SCREEN AND LOGOUT
// ============================================

function showUserSuccessScreen() {
    const authCard = document.querySelector(".auth-card");

    if (!authCard) {
        console.error("Authentication card was not found.");
        return;
    }

    // Hide login and registration forms
    const forms = [
        loginForm,
        accountForm,
        forgotPasswordForm,
        resetPasswordForm
    ];

    forms.forEach(form => {
        if (form) form.style.display = "none";
    });

    // Hide authentication tabs
    const authTabs = document.getElementById("authTabs");

    if (authTabs) {
        authTabs.style.display = "none";
    }

    // Remove any previous authentication message
    const oldMessage = document.getElementById("authMessage");

    if (oldMessage) {
        oldMessage.remove();
    }

    // Create success panel if it does not exist
    let panel = document.getElementById("userSuccessPanel");

    if (!panel) {
        panel = document.createElement("div");
        panel.id = "userSuccessPanel";

        panel.innerHTML = `
            <div class="user-success-icon">✓</div>

            <h2>You are verified!</h2>

            <p>You have successfully logged in.</p>

            <button
                type="button"
                id="userLogoutBtn"
            >
                Logout
            </button>
        `;

        authCard.appendChild(panel);
    }

    panel.style.display = "block";

    // Attach logout event
    const logoutBtn = document.getElementById("userLogoutBtn");

    if (logoutBtn) {
        logoutBtn.onclick = logoutUser;
    }

    // Ensure authentication screen is visible
    if (authScreen) {
        authScreen.style.display = "flex";
    }

    if (dashboardScreen) {
        dashboardScreen.style.display = "none";
    }
}

async function logoutUser() {
    const confirmed = window.confirm(
        "Are you sure you want to log out?"
    );

    if (!confirmed) return;

    // Clear authentication token
    localStorage.removeItem(TOKEN_KEY);

    // Stop any active frontend camera operations
    stopStatusPolling();
    stopSignupCamera();
    stopFaceVerificationDisplay();

    clearTimeout(reconnectTimer);
    clearTimeout(faceVerificationTimer);

    if (registrationStream) {
        registrationStream.getTracks().forEach(track => track.stop());
        registrationStream = null;
    }

    if (registrationVideo) {
        registrationVideo.pause();
        registrationVideo.srcObject = null;
        registrationVideo.style.display = "none";
    }

    // Return to login page
    window.location.replace("index.html");
}


// ============================================
// 5. ROLE-BASED REDIRECTION
// ============================================

function redirectByRole(user) {
    const role = String(user?.role || "")
        .trim()
        .toUpperCase();

    if (role === "ADMIN") {
        window.location.replace("admin-dashboard.html");
        return;
    }

    if (role === "USER") {
        showUserSuccessScreen();
        return;
    }

    console.error("Invalid user role:", role);

    localStorage.removeItem(TOKEN_KEY);
    redirectToLogin();
}

function showDashboard(user) {
    if (authScreen) authScreen.style.display = "none";
    if (dashboardScreen) dashboardScreen.style.display = "block";

    const displayName = user?.name || user?.email || "User";

    const adminName = document.getElementById("adminName");

    const profileName = document.querySelector(
        ".profile span:nth-child(2)"
    );

    const avatar = document.querySelector(".profile .avatar");

    if (adminName) {
        adminName.textContent = displayName;
    } else if (profileName) {
        profileName.textContent = displayName;
    }

    if (avatar) {
        avatar.textContent = displayName.charAt(0).toUpperCase();
    }

    updateDashboardStatistics();
}


// ============================================
// 6. SIGNUP FACE CAPTURE
// ============================================

function updateSignupSampleDisplay() {
    if (signupSampleGrid) {
        const slots =
            signupSampleGrid.querySelectorAll(".sample-slot");

        slots.forEach((slot, index) => {
            const captured = Boolean(signupSamples[index]);

            slot.textContent = captured ? "✓" : "📷";
            slot.classList.toggle("captured", captured);
        });
    }

    if (signupSampleCount) {
        signupSampleCount.textContent =
            `${signupSamples.length} / 5`;
    }

    if (signupSubmitButton) {
        signupSubmitButton.disabled =
            signupSamples.length !== 5 || signupSubmitting;
    }

    if (captureSignupFaceButton) {
        captureSignupFaceButton.disabled =
            !signupStream?.active ||
            signupSamples.length >= 5 ||
            signupSubmitting;
    }
}

async function startSignupCamera() {
    if (signupCameraStarting || signupStream?.active) {
        return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
        showMessage(
            accountMessage,
            "Camera access requires localhost or HTTPS.",
            true
        );
        return;
    }

    if (!signupVideo || !signupCanvas) {
        showMessage(
            accountMessage,
            "Signup camera elements are missing from index.html.",
            true
        );
        return;
    }

    signupCameraStarting = true;

    if (signupCaptureStatus) {
        signupCaptureStatus.textContent = "Starting camera...";
    }

    if (startSignupCameraButton) {
        startSignupCameraButton.disabled = true;
    }

    try {
        signupStream =
            await navigator.mediaDevices.getUserMedia({
                video: {
                    width: { ideal: 640 },
                    height: { ideal: 480 },
                    facingMode: "user"
                },
                audio: false
            });

        signupVideo.srcObject = signupStream;
        signupVideo.style.display = "block";

        await signupVideo.play();

        if (!signupVideo.videoWidth) {
            await new Promise((resolve, reject) => {
                const timeout = setTimeout(() => {
                    reject(new Error("Camera video did not start."));
                }, 5000);

                signupVideo.addEventListener(
                    "loadeddata",
                    () => {
                        clearTimeout(timeout);
                        resolve();
                    },
                    { once: true }
                );
            });
        }

        if (stopSignupCameraButton) {
            stopSignupCameraButton.disabled = false;
        }

        updateSignupSampleDisplay();

        if (signupCaptureStatus) {
            signupCaptureStatus.textContent =
                "Camera started. Position your face and capture five samples.";
        }

    } catch (error) {
        console.error("Signup camera error:", error);

        stopSignupCamera();

        showMessage(
            accountMessage,
            error.message || "Could not start signup camera.",
            true
        );

        if (signupCaptureStatus) {
            signupCaptureStatus.textContent =
                "Camera could not start.";
        }

    } finally {
        signupCameraStarting = false;
    }
}

function stopSignupCamera() {
    if (signupStream) {
        signupStream.getTracks().forEach(track => track.stop());
        signupStream = null;
    }

    if (signupVideo) {
        signupVideo.pause();
        signupVideo.srcObject = null;
        signupVideo.style.display = "none";
    }

    if (startSignupCameraButton) {
        startSignupCameraButton.disabled = false;
    }

    if (stopSignupCameraButton) {
        stopSignupCameraButton.disabled = true;
    }

    if (captureSignupFaceButton) {
        captureSignupFaceButton.disabled = true;
    }
}

function captureSignupSample() {
    if (!signupStream?.active || !signupVideo?.videoWidth) {
        showMessage(
            accountMessage,
            "Start the camera before capturing your face.",
            true
        );
        return;
    }

    if (signupSamples.length >= 5) {
        showMessage(
            accountMessage,
            "All five samples have already been captured."
        );
        return;
    }

    signupCanvas.width = signupVideo.videoWidth;
    signupCanvas.height = signupVideo.videoHeight;

    const context = signupCanvas.getContext("2d");

    if (!context) {
        showMessage(
            accountMessage,
            "Could not capture the camera image.",
            true
        );
        return;
    }

    context.drawImage(
        signupVideo,
        0,
        0,
        signupCanvas.width,
        signupCanvas.height
    );

    signupSamples.push(
        signupCanvas.toDataURL("image/jpeg", 0.9)
    );

    updateSignupSampleDisplay();

    if (signupCaptureStatus) {
        signupCaptureStatus.textContent =
            signupSamples.length === 5
                ? "All five samples captured. You can create your account."
                : `Sample ${signupSamples.length} captured. Adjust your head slightly and capture the next sample.`;
    }

    showMessage(
        accountMessage,
        `${signupSamples.length} of 5 face samples captured.`
    );
}

function resetSignupSamples() {
    signupSamples = [];

    updateSignupSampleDisplay();

    if (signupCaptureStatus) {
        signupCaptureStatus.textContent =
            signupStream?.active
                ? "Samples cleared. Capture five new samples."
                : "Samples cleared. Start the camera to begin again.";
    }

    showMessage(accountMessage, "");
}

if (startSignupCameraButton) {
    startSignupCameraButton.addEventListener(
        "click",
        startSignupCamera
    );
}

if (captureSignupFaceButton) {
    captureSignupFaceButton.addEventListener(
        "click",
        captureSignupSample
    );
}

if (stopSignupCameraButton) {
    stopSignupCameraButton.addEventListener("click", () => {
        stopSignupCamera();

        if (signupCaptureStatus) {
            signupCaptureStatus.textContent =
                "Camera stopped. Your captured samples are preserved.";
        }
    });
}

if (resetSignupSamplesButton) {
    resetSignupSamplesButton.addEventListener(
        "click",
        resetSignupSamples
    );
}


// ============================================
// 7. AUTH FORM SWITCHING
// ============================================

function showAuthForm(formToShow) {
    stopSignupCamera();

    // Hide success panel when switching forms
    const successPanel =
        document.getElementById("userSuccessPanel");

    if (successPanel) {
        successPanel.style.display = "none";
    }

    const forms = [
        loginForm,
        accountForm,
        forgotPasswordForm,
        resetPasswordForm
    ];

    forms.forEach(form => {
        if (form) form.style.display = "none";
    });

    if (formToShow) {
        formToShow.style.display = "block";
    }

    const authTabs = document.getElementById("authTabs");

    if (authTabs) {
        authTabs.style.display =
            formToShow === loginForm || formToShow === accountForm
                ? "flex"
                : "none";
    }

    if (showLoginButton && showRegisterButton) {
        const isLogin = formToShow === loginForm;

        showLoginButton.classList.toggle("primary", isLogin);
        showLoginButton.classList.toggle("neutral", !isLogin);

        showRegisterButton.classList.toggle("primary", !isLogin);
        showRegisterButton.classList.toggle("neutral", isLogin);
    }
}

if (showLoginButton) {
    showLoginButton.addEventListener("click", () => {
        showAuthForm(loginForm);
        showMessage(loginMessage, "");
        showMessage(accountMessage, "");
    });
}

if (showRegisterButton) {
    showRegisterButton.addEventListener("click", () => {
        showAuthForm(accountForm);
        showMessage(loginMessage, "");
        showMessage(accountMessage, "");
    });
}

if (showForgotPasswordLink) {
    showForgotPasswordLink.addEventListener("click", event => {
        event.preventDefault();

        showAuthForm(forgotPasswordForm);
        showMessage(forgotMessage, "");
    });
}

document.querySelectorAll(".backToLogin").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();

        showAuthForm(loginForm);
        showMessage(loginMessage, "");
    });
});


// ============================================
// 8. CREATE ACCOUNT WITH FACE REGISTRATION
// ============================================

if (accountForm) {
    accountForm.addEventListener("submit", async event => {
        event.preventDefault();

        if (signupSubmitting) return;

        const name =
            document.getElementById("accountName")?.value.trim();

        const email =
            document.getElementById("accountEmail")?.value.trim();

        const password =
            document.getElementById("accountPassword")?.value;

        if (!name || !email || !password) {
            showMessage(
                accountMessage,
                "Please fill in all required fields.",
                true
            );
            return;
        }

        if (password.length < 8) {
            showMessage(
                accountMessage,
                "Password must contain at least 8 characters.",
                true
            );
            return;
        }

        if (signupSamples.length !== 5) {
            showMessage(
                accountMessage,
                "Please capture exactly five face samples before creating your account.",
                true
            );
            return;
        }

        signupSubmitting = true;

        if (signupSubmitButton) {
            signupSubmitButton.disabled = true;
            signupSubmitButton.textContent = "Creating Account...";
        }

        if (captureSignupFaceButton) {
            captureSignupFaceButton.disabled = true;
        }

        showMessage(
            accountMessage,
            "Creating your account and registering your face..."
        );

        try {
            const images = signupSamples.map(
                image => image.split(",")[1]
            );

            const data = await postJSON(
                "/api/auth/register",
                {
                    name,
                    email,
                    password,
                    images
                }
            );

            stopSignupCamera();

            showMessage(
                accountMessage,
                data.message ||
                "Account and face registered successfully."
            );

            const loginEmail =
                document.getElementById("loginEmail");

            const loginPassword =
                document.getElementById("loginPassword");

            if (loginEmail) {
                loginEmail.value = email;
            }

            if (loginPassword) {
                loginPassword.value = "";
            }

            signupSamples = [];
            updateSignupSampleDisplay();

            accountForm.reset();

            if (signupCaptureStatus) {
                signupCaptureStatus.textContent =
                    "Registration completed successfully.";
            }

            setTimeout(() => {
                showAuthForm(loginForm);

                showMessage(
                    loginMessage,
                    "Account created successfully. Please log in."
                );
            }, 1200);

        } catch (error) {
            console.error("Account registration error:", error);

            showMessage(
                accountMessage,
                error.message || "Could not create your account.",
                true
            );

        } finally {
            signupSubmitting = false;

            if (signupSubmitButton) {
                signupSubmitButton.textContent = "Create Account";
                signupSubmitButton.disabled =
                    signupSamples.length !== 5;
            }

            updateSignupSampleDisplay();
        }
    });
}

updateSignupSampleDisplay();


// ============================================
// 9. FACE VERIFICATION SCREEN
// ============================================

function createFaceVerificationScreen() {
    let screen = document.getElementById("faceVerificationScreen");

    if (screen) return screen;

    const authCard = document.querySelector(".auth-card");

    if (!authCard) {
        throw new Error("Authentication card was not found.");
    }

    screen = document.createElement("section");
    screen.id = "faceVerificationScreen";
    screen.style.display = "none";
    screen.style.textAlign = "center";
    screen.style.marginTop = "20px";

    screen.innerHTML = `
        <h2>Face Verification</h2>

        <p id="faceVerificationMessage"
           style="color:#475569; margin:12px 0;">
            Preparing your camera...
        </p>

        <div style="
            width:100%;
            max-width:420px;
            margin:16px auto;
            background:#0f172a;
            border-radius:12px;
            overflow:hidden;
            min-height:240px;
            display:flex;
            align-items:center;
            justify-content:center;
        ">
            <img
                id="faceVerificationFeed"
                alt="Face verification camera"
                style="width:100%;display:block;"
            >
        </div>

        <div style="
            background:#f1f5f9;
            border-radius:10px;
            padding:14px;
            margin:12px 0;
        ">
            <p><strong>Liveness instruction</strong></p>

            <p id="faceLivenessInstruction">
                Waiting for face detection...
            </p>

            <p id="faceVerificationProgress"
               style="margin-top:8px;color:#64748b;">
                Verification not started.
            </p>
        </div>

        <button
            type="button"
            id="cancelFaceVerification"
            class="btn neutral full-width"
        >
            Cancel Verification
        </button>
    `;

    authCard.appendChild(screen);

    return screen;
}

function showFaceVerificationScreen() {
    const screen = createFaceVerificationScreen();

    const forms = [
        loginForm,
        accountForm,
        forgotPasswordForm,
        resetPasswordForm
    ];

    forms.forEach(form => {
        if (form) form.style.display = "none";
    });

    const tabs = document.getElementById("authTabs");

    if (tabs) tabs.style.display = "none";

    const successPanel =
        document.getElementById("userSuccessPanel");

    if (successPanel) {
        successPanel.style.display = "none";
    }

    screen.style.display = "block";

    return screen;
}

function updateFaceVerificationUI(messageText, liveness = null) {
    const messageElement =
        document.getElementById("faceVerificationMessage");

    const instructionElement =
        document.getElementById("faceLivenessInstruction");

    const progressElement =
        document.getElementById("faceVerificationProgress");

    if (messageElement) {
        messageElement.textContent = messageText;
    }

    if (liveness) {
        if (instructionElement) {
            instructionElement.textContent =
                liveness.status_text ||
                liveness.direction ||
                "Complete the liveness instruction.";
        }

        if (progressElement) {
            progressElement.textContent =
                `Liveness progress: ${
                    liveness.done
                        ? liveness.total
                        : liveness.total
                            ? "In progress"
                            : 0
                } / ${liveness.total ?? 0}`;
        }
    }
}


// ============================================
// 10. FACE VERIFICATION CAMERA
// ============================================

function stopFaceVerificationDisplay() {
    clearTimeout(faceVerificationTimer);
    faceVerificationTimer = null;

    if (faceVerificationImage) {
        faceVerificationImage.removeAttribute("src");
        faceVerificationImage = null;
    }

    const screen =
        document.getElementById("faceVerificationScreen");

    if (screen) {
        screen.style.display = "none";
    }
}

async function cancelFaceVerification(showLogin = true) {
    faceVerificationActive = false;

    clearTimeout(faceVerificationTimer);
    faceVerificationTimer = null;

    const challenge = faceChallengeToken;
    faceChallengeToken = null;

    stopFaceVerificationDisplay();

    if (challenge) {
        try {
            await postJSON(
                "/api/auth/face/cancel",
                { challenge_token: challenge }
            );
        } catch (error) {
            console.warn(
                "Face verification cancellation:",
                error
            );
        }
    }

    if (showLogin) {
        showAuthForm(loginForm);

        showMessage(
            loginMessage,
            "Face verification cancelled. Please log in again.",
            true
        );
    }
}

async function startFaceVerification(challengeToken, user) {
    faceChallengeToken = challengeToken;
    faceVerificationActive = true;
    faceVerificationInProgress = false;

    showFaceVerificationScreen();

    faceVerificationImage =
        document.getElementById("faceVerificationFeed");

    const cancelButton =
        document.getElementById("cancelFaceVerification");

    if (cancelButton) {
        cancelButton.onclick = () => {
            cancelFaceVerification(true);
        };
    }

    updateFaceVerificationUI(
        "Starting the authentication camera..."
    );

    try {
        await postJSON(
            "/api/auth/face/start",
            { challenge_token: challengeToken }
        );

        if (!faceVerificationActive) return;

        if (faceVerificationImage) {
            faceVerificationImage.src =
                `${API_BASE_URL}/api/camera/stream?t=${Date.now()}`;
        }

        updateFaceVerificationUI(
            "Camera started. Look directly at the camera."
        );

        await pollFaceVerification(user);

    } catch (error) {
        console.error("Face verification start error:", error);

        await cancelFaceVerification(false);

        showAuthForm(loginForm);

        showMessage(
            loginMessage,
            error.message || "Could not start face verification.",
            true
        );
    }
}


// ============================================
// 11. FACE VERIFICATION POLLING
// ============================================


async function pollFaceVerification(user) {
    if (
        !faceVerificationActive ||
        !faceChallengeToken ||
        faceVerificationInProgress
    ) {
        return;
    }

    faceVerificationInProgress = true;

    try {
        const result = await postJSON(
            "/api/auth/face/verify",
            {
                challenge_token: faceChallengeToken
            }
        );

        console.log("Face verification response:", result);

        if (!faceVerificationActive) return;

        // Verification is still in progress.
        if (!result.verified) {
            updateFaceVerificationUI(
                result.message || "Verifying your face...",
                result.liveness
            );
            return;
        }

        // Verify that the backend returned an access token.
        if (!result.access_token) {
            throw new Error(
                "Access token was not returned."
            );
        }

        const authenticatedUser = result.user || user;

        if (!authenticatedUser?.role) {
            throw new Error(
                "Authenticated user information is incomplete."
            );
        }

        // Stop polling immediately.
        faceVerificationActive = false;

        clearTimeout(faceVerificationTimer);
        faceVerificationTimer = null;

        faceChallengeToken = null;

        // Store JWT before navigation.
        localStorage.setItem(
            TOKEN_KEY,
            result.access_token
        );

        console.log("Authentication successful.");

        // Start camera cleanup without waiting for it.
        stopFaceVerificationDisplay();

        // Navigate immediately.
        redirectByRole(authenticatedUser);

        return;

    } catch (error) {
        console.error("Face verification error:", error);

        faceVerificationActive = false;

        clearTimeout(faceVerificationTimer);
        faceVerificationTimer = null;

        await cancelFaceVerification(false);

        showAuthForm(loginForm);

        showMessage(
            loginMessage,
            error.message ||
            "Face verification failed. Please log in again.",
            true
        );

    } finally {
        faceVerificationInProgress = false;

        if (
            faceVerificationActive &&
            faceChallengeToken
        ) {
            faceVerificationTimer = setTimeout(
                () => pollFaceVerification(user),
                FACE_POLL_INTERVAL
            );
        }
    }
}
// ============================================
// 12. LOGIN - PASSWORD THEN FACE
// ============================================

if (loginForm) {
    loginForm.addEventListener("submit", async event => {
        event.preventDefault();

        if (faceVerificationActive) return;

        const email =
            document.getElementById("loginEmail")?.value.trim();

        const password =
            document.getElementById("loginPassword")?.value;

        if (!email || !password) {
            showMessage(
                loginMessage,
                "Enter your email and password.",
                true
            );
            return;
        }

        showMessage(
            loginMessage,
            "Verifying your email and password..."
        );

        try {
            const data = await postJSON(
                "/api/auth/login",
                { email, password }
            );

            if (
                !data.requires_face_verification ||
                !data.challenge_token
            ) {
                throw new Error(
                    "The server did not return a valid face-verification challenge."
                );
            }

            showMessage(
                loginMessage,
                "Password verified. Starting face verification..."
            );

            await startFaceVerification(
                data.challenge_token,
                data.user
            );

        } catch (error) {
            console.error("Login error:", error);

            showMessage(
                loginMessage,
                error.message || "Unable to log in.",
                true
            );
        }
    });
}


// ============================================
// 13. FORGOT PASSWORD
// ============================================

if (forgotPasswordForm) {
    forgotPasswordForm.addEventListener("submit", async event => {
        event.preventDefault();

        const email =
            document.getElementById("forgotEmail")?.value.trim();

        if (!email) {
            showMessage(
                forgotMessage,
                "Enter your registered email address.",
                true
            );
            return;
        }

        resetEmail = email;

        showMessage(
            forgotMessage,
            "Sending password reset code..."
        );

        try {
            const data = await postJSON(
                "/api/auth/forgot-password",
                { email }
            );

            showMessage(
                forgotMessage,
                data.message ||
                "If your account exists, an OTP has been sent."
            );

            setTimeout(() => {
                showAuthForm(resetPasswordForm);

                const resetToken =
                    document.getElementById("resetToken");

                if (resetToken) resetToken.value = "";

                showMessage(resetMessage, "");
            }, 1000);

        } catch (error) {
            console.error("Forgot password error:", error);

            showMessage(
                forgotMessage,
                error.message || "Could not send reset code.",
                true
            );
        }
    });
}


// ============================================
// 14. RESET PASSWORD
// ============================================

if (resetPasswordForm) {
    resetPasswordForm.addEventListener("submit", async event => {
        event.preventDefault();

        const otp =
            document.getElementById("resetToken")?.value.trim();

        const newPassword =
            document.getElementById("newPassword")?.value;

        const confirmPassword =
            document.getElementById("confirmPassword")?.value;

        if (!resetEmail) {
            showMessage(
                resetMessage,
                "Please request a password reset code first.",
                true
            );
            return;
        }

        if (!otp || !newPassword || !confirmPassword) {
            showMessage(
                resetMessage,
                "Please fill in all fields.",
                true
            );
            return;
        }

        if (!/^\d{6}$/.test(otp)) {
            showMessage(
                resetMessage,
                "Enter the six-digit OTP sent to your email.",
                true
            );
            return;
        }

        if (newPassword !== confirmPassword) {
            showMessage(
                resetMessage,
                "Passwords do not match.",
                true
            );
            return;
        }

        showMessage(
            resetMessage,
            "Updating your password..."
        );

        try {
            const data = await postJSON(
                "/api/auth/reset-password",
                {
                    email: resetEmail,
                    otp,
                    new_password: newPassword,
                    confirm_password: confirmPassword
                }
            );

            showMessage(
                resetMessage,
                data.message || "Password changed successfully."
            );

            resetPasswordForm.reset();
            resetEmail = "";

            setTimeout(() => {
                showAuthForm(loginForm);

                showMessage(
                    loginMessage,
                    "Password changed successfully. Please log in."
                );
            }, 1200);

        } catch (error) {
            console.error("Reset password error:", error);

            showMessage(
                resetMessage,
                error.message || "Could not reset your password.",
                true
            );
        }
    });
}


// ============================================
// 15. SESSION RESTORATION
// ============================================

async function restoreSession() {
    const currentPage = getCurrentPage();

    const isAuthPage = currentPage === "index.html";

    const isDashboardPage =
        currentPage === "admin-dashboard.html" ||
        currentPage === "user-dashboard.html";

    if (!isAuthPage && !isDashboardPage) return;

    const token = getToken();

    if (!token) {
        if (isAuthPage) {
            if (authScreen) authScreen.style.display = "flex";
            if (dashboardScreen) dashboardScreen.style.display = "none";
        } else {
            window.location.replace("index.html");
        }

        return;
    }

    try {
        const response = await fetch(
            `${API_BASE_URL}/api/auth/me`,
            {
                headers: {
                    Authorization: `Bearer ${token}`
                }
            }
        );

        if (
            response.status === 401 ||
            response.status === 403
        ) {
            redirectToLogin();
            return;
        }

        if (!response.ok) {
            throw new Error(
                `Session verification failed: HTTP ${response.status}`
            );
        }

        const responseData = await readResponse(response);
        const user = responseData.user;

        if (!user) {
            throw new Error("User information is missing.");
        }

        const role = String(user.role || "")
            .trim()
            .toUpperCase();

        if (role !== "ADMIN" && role !== "USER") {
            redirectToLogin();
            return;
        }

        const verifiedUser = {
            ...user,
            role
        };

        // USER has no dashboard.
        if (role === "USER") {
            if (!isAuthPage) {
                window.location.replace("index.html");
                return;
            }

            // Show success screen when USER refreshes the page.
            showUserSuccessScreen();
            return;
        }

        // ADMIN session handling.
        if (role === "ADMIN") {
            if (isAuthPage) {
                redirectByRole(verifiedUser);
                return;
            }

            if (currentPage !== "admin-dashboard.html") {
                window.location.replace("admin-dashboard.html");
                return;
            }

            showDashboard(verifiedUser);
        }

    } catch (error) {
        console.error("Session restoration error:", error);

        showMessage(
            isAuthPage ? loginMessage : message,
            "Cannot verify your session. Check that the backend is running.",
            true
        );
    }
}


// ============================================
// 16. CAMERA STATUS
// ============================================

async function updateDashboardStatus() {
    try {
        const response = await fetch(
            `${API_BASE_URL}/api/camera/status`
        );

        if (!response.ok) {
            throw new Error(
                `Camera status request failed: ${response.status}`
            );
        }

        const data = await readResponse(response);

        if (recognitionStatusElement) {
            recognitionStatusElement.textContent =
                data.recognition_status ??
                data.status ??
                "Waiting for recognition";
        }

        if (recognizedNameElement) {
            recognizedNameElement.textContent =
                data.name ?? data.recognized_name ?? "—";
        }

        if (similarityScoreElement) {
            const similarity =
                data.similarity ?? data.similarity_score;

            similarityScoreElement.textContent =
                similarity == null
                    ? "—"
                    : `${(Number(similarity) * 100).toFixed(2)}%`;
        }

        if (livenessStatusElement) {
            livenessStatusElement.textContent =
                data.liveness_status ?? "Not verified";
        }

    } catch (error) {
        console.error("Camera status update failed:", error);
    }
}

function startStatusPolling() {
    updateDashboardStatus();

    if (statusPollingInterval === null) {
        statusPollingInterval = setInterval(
            updateDashboardStatus,
            500
        );
    }
}

function stopStatusPolling() {
    if (statusPollingInterval !== null) {
        clearInterval(statusPollingInterval);
        statusPollingInterval = null;
    }
}


// ============================================
// 17. DASHBOARD CAMERA STREAM
// ============================================

function connectCameraStream() {
    if (!cameraFeed || !recognitionActive) return;

    cameraFeed.onerror = () => {
        if (!recognitionActive) return;

        if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
            showMessage(
                message,
                "Camera stream disconnected. Press Start to try again.",
                true
            );
            return;
        }

        reconnectAttempts++;

        showMessage(
            message,
            `Reconnecting camera (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS})...`
        );

        clearTimeout(reconnectTimer);

        reconnectTimer = setTimeout(() => {
            if (recognitionActive) {
                cameraFeed.src =
                    `${API_BASE_URL}/api/camera/stream?t=${Date.now()}`;
            }
        }, 1000);
    };

    cameraFeed.onload = () => {
        reconnectAttempts = 0;
    };

    cameraFeed.style.display = "block";

    cameraFeed.src =
        `${API_BASE_URL}/api/camera/stream?t=${Date.now()}`;
}

async function startBackendCamera() {
    try {
        const response = await fetch(
            `${API_BASE_URL}/api/camera/start`,
            { method: "POST" }
        );

        const data = await readResponse(response);

        if (!response.ok) {
            throw new Error(
                getErrorMessage(
                    data,
                    "Could not start the camera."
                )
            );
        }

        recognitionActive = true;
        reconnectAttempts = 0;

        if (cameraPlaceholder) {
            cameraPlaceholder.style.display = "none";
        }

        connectCameraStream();
        startStatusPolling();

        showMessage(message, "Recognition camera started.");

    } catch (error) {
        console.error("Camera start error:", error);

        if (cameraPlaceholder) {
            cameraPlaceholder.textContent = error.message;
            cameraPlaceholder.style.display = "block";
        }

        showMessage(
            message,
            `Camera error: ${error.message}`,
            true
        );
    }
}

async function stopBackendCamera() {
    recognitionActive = false;

    clearTimeout(reconnectTimer);
    stopStatusPolling();

    if (cameraFeed) {
        cameraFeed.onerror = null;
        cameraFeed.onload = null;
        cameraFeed.removeAttribute("src");
        cameraFeed.style.display = "none";
    }

    if (cameraPlaceholder) {
        cameraPlaceholder.style.display = "block";
        cameraPlaceholder.textContent = "Camera is stopped";
    }

    try {
        const response = await fetch(
            `${API_BASE_URL}/api/camera/stop`,
            { method: "POST" }
        );

        if (!response.ok) {
            console.warn(
                "Camera stop returned:",
                response.status
            );
        }

    } catch (error) {
        console.error("Camera stop request failed:", error);
    }
}

if (startButton) {
    startButton.addEventListener("click", async () => {
        showMessage(message, "Starting recognition camera...");
        await startBackendCamera();
    });
}

if (stopButton) {
    stopButton.addEventListener("click", async () => {
        await stopBackendCamera();
        showMessage(message, "Recognition camera stopped.");
    });
}

if (clearButton) {
    clearButton.addEventListener("click", () => {
        if (recognitionStatusElement) {
            recognitionStatusElement.textContent =
                "Waiting for recognition";
        }

        if (recognizedNameElement) {
            recognizedNameElement.textContent = "—";
        }

        if (similarityScoreElement) {
            similarityScoreElement.textContent = "—";
        }

        if (livenessStatusElement) {
            livenessStatusElement.textContent = "Not verified";
        }

        showMessage(message, "Recognition display cleared.");
    });
}


// ============================================
// 18. REGISTER FACE - FIVE SAMPLES
// ============================================

if (registrationForm) {
    registrationForm.addEventListener("submit", async event => {
        event.preventDefault();

        if (registrationInProgress) return;

        const token = getToken();
        const name = personNameInput?.value.trim();

        if (!token) {
            redirectToLogin();
            return;
        }

        if (!name) {
            showMessage(
                registrationMessage,
                "Please enter a person's name.",
                true
            );
            return;
        }

        if (!registrationVideo || !registrationCanvas) {
            showMessage(
                registrationMessage,
                "Registration video or canvas is missing.",
                true
            );
            return;
        }

        registrationInProgress = true;
        registrationSamples = [];

        if (sampleCountElement) {
            sampleCountElement.textContent = "0 / 5";
        }

        const dashboardSlots =
            document.querySelectorAll(
                "#registrationForm .sample-slot"
            );

        dashboardSlots.forEach(slot => {
            slot.textContent = "📷";
            slot.style.color = "";
        });

        showMessage(
            registrationMessage,
            "Preparing registration camera..."
        );

        try {
            await stopBackendCamera();

            if (!navigator.mediaDevices?.getUserMedia) {
                throw new Error(
                    "Camera access requires localhost or HTTPS."
                );
            }

            registrationStream =
                await navigator.mediaDevices.getUserMedia({
                    video: {
                        width: { ideal: 640 },
                        height: { ideal: 480 }
                    },
                    audio: false
                });

            registrationVideo.srcObject = registrationStream;
            registrationVideo.style.display = "block";

            await registrationVideo.play();

            if (!registrationVideo.videoWidth) {
                await new Promise((resolve, reject) => {
                    const timeout = setTimeout(() => {
                        reject(
                            new Error("Registration video did not start.")
                        );
                    }, 5000);

                    registrationVideo.addEventListener(
                        "loadeddata",
                        () => {
                            clearTimeout(timeout);
                            resolve();
                        },
                        { once: true }
                    );
                });
            }

            for (let i = 0; i < 5; i++) {
                if (captureStatus) {
                    captureStatus.textContent =
                        `Capturing image ${i + 1} of 5. Look at the camera and adjust your head slightly.`;
                }

                await new Promise(resolve =>
                    setTimeout(resolve, 1800)
                );

                if (!registrationStream?.active) {
                    throw new Error(
                        "Registration camera was stopped."
                    );
                }

                registrationCanvas.width =
                    registrationVideo.videoWidth;

                registrationCanvas.height =
                    registrationVideo.videoHeight;

                const context =
                    registrationCanvas.getContext("2d");

                if (!context) {
                    throw new Error(
                        "Could not capture camera image."
                    );
                }

                context.drawImage(
                    registrationVideo,
                    0,
                    0,
                    registrationCanvas.width,
                    registrationCanvas.height
                );

                registrationSamples.push(
                    registrationCanvas.toDataURL("image/jpeg", 0.9)
                );

                if (sampleCountElement) {
                    sampleCountElement.textContent =
                        `${registrationSamples.length} / 5`;
                }

                if (dashboardSlots[i]) {
                    dashboardSlots[i].textContent = "✓";
                    dashboardSlots[i].style.color = "green";
                }
            }

            if (captureStatus) {
                captureStatus.textContent =
                    "Five images captured. Registering face...";
            }

            showMessage(
                registrationMessage,
                "Sending images to the server..."
            );

            const response = await fetch(
                `${API_BASE_URL}/api/register`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Authorization: `Bearer ${token}`
                    },
                    body: JSON.stringify({
                        name,
                        images: registrationSamples.map(
                            image => image.split(",")[1]
                        )
                    })
                }
            );

            const result = await readResponse(response);

            if (response.status === 401) {
                redirectToLogin();

                throw new Error(
                    "Your session expired. Please log in again."
                );
            }

            if (!response.ok) {
                throw new Error(
                    getErrorMessage(
                        result,
                        `Face registration failed: HTTP ${response.status}`
                    )
                );
            }

            showMessage(
                registrationMessage,
                `Face registered successfully for ${result.name || name}.`
            );

            if (captureStatus) {
                captureStatus.textContent =
                    "Face registration completed successfully.";
            }

            await updateDashboardStatistics();

        } catch (error) {
            console.error("Face registration error:", error);

            showMessage(
                registrationMessage,
                error.message || "Face registration failed.",
                true
            );

            if (captureStatus) {
                captureStatus.textContent =
                    "Registration failed. Check the error message.";
            }

        } finally {
            if (registrationStream) {
                registrationStream.getTracks().forEach(
                    track => track.stop()
                );

                registrationStream = null;
            }

            if (registrationVideo) {
                registrationVideo.srcObject = null;
                registrationVideo.style.display = "none";
            }

            registrationInProgress = false;
        }
    });
}


// ============================================
// 19. DASHBOARD STATISTICS
// ============================================

async function updateDashboardStatistics() {
    if (!getToken()) return;

    try {
        const response = await authorizedFetch(
            `${API_BASE_URL}/api/dashboard/stats`
        );

        if (response.status === 404) return;

        const stats = await readResponse(response);

        if (!response.ok) {
            throw new Error(
                getErrorMessage(
                    stats,
                    "Could not load dashboard statistics."
                )
            );
        }

        const totalUsers =
            document.getElementById("totalUsers");

        const successfulRecognitions =
            document.getElementById("successfulRecognitions");

        const unknownAttempts =
            document.getElementById("unknownAttempts");

        const todayActivity =
            document.getElementById("todayActivity");

        if (totalUsers) {
            totalUsers.textContent = stats.registeredPeople ?? 0;
        }

        if (successfulRecognitions) {
            successfulRecognitions.textContent =
                stats.successfulRecognitions ?? 0;
        }

        if (unknownAttempts) {
            unknownAttempts.textContent =
                stats.unknownAttempts ?? 0;
        }

        if (todayActivity) {
            todayActivity.textContent =
                stats.todayActivity ?? 0;
        }

        renderRecentActivity(stats.recentActivity || []);

    } catch (error) {
        console.error(
            "Dashboard statistics unavailable:",
            error
        );
    }
}

function renderRecentActivity(activities) {
    const tableBody =
        document.getElementById("activityTable");

    if (!tableBody) return;

    tableBody.replaceChildren();

    if (!Array.isArray(activities) || activities.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 4;
        cell.textContent = "No recent activity available.";

        row.appendChild(cell);
        tableBody.appendChild(row);

        return;
    }

    activities.forEach(activity => {
        const row = document.createElement("tr");

        const timeCell = document.createElement("td");
        const nameCell = document.createElement("td");
        const resultCell = document.createElement("td");
        const scoreCell = document.createElement("td");

        const rawTime = activity.time || activity.created_at;
        const date = rawTime ? new Date(rawTime) : null;

        timeCell.textContent =
            date && !Number.isNaN(date.getTime())
                ? date.toLocaleString()
                : rawTime || "—";

        nameCell.textContent = activity.name || "Unknown";
        resultCell.textContent = activity.result || "—";

        scoreCell.textContent =
            activity.similarity == null
                ? "—"
                : Number(activity.similarity).toFixed(4);

        row.append(
            timeCell,
            nameCell,
            resultCell,
            scoreCell
        );

        tableBody.appendChild(row);
    });
}


// ============================================
// 20. BACKEND HEALTH CHECK
// ============================================

async function checkBackendConnection() {
    const systemStatus =
        document.getElementById("systemStatus");

    try {
        const response = await fetch(
            `${API_BASE_URL}/api/health`
        );

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const data = await readResponse(response);

        if (systemStatus) {
            systemStatus.textContent =
                data.status || data.message || "Backend connected";
        }

    } catch (error) {
        console.error(
            "Backend health check failed:",
            error
        );

        if (systemStatus) {
            systemStatus.textContent = "Backend unavailable";
        }
    }
}


// ============================================
// 21. ADMIN LOGOUT
// ============================================

if (logoutButton) {
    logoutButton.addEventListener("click", async () => {
        const confirmed = window.confirm(
            "Are you sure you want to log out?"
        );

        if (!confirmed) return;

        stopStatusPolling();

        if (faceVerificationActive) {
            await cancelFaceVerification(false);
        }

        await stopBackendCamera();

        stopSignupCamera();

        if (registrationStream) {
            registrationStream.getTracks().forEach(
                track => track.stop()
            );

            registrationStream = null;
        }

        if (registrationVideo) {
            registrationVideo.srcObject = null;
            registrationVideo.style.display = "none";
        }

        localStorage.removeItem(TOKEN_KEY);

        window.location.replace("index.html");
    });
}


// ============================================
// 22. NAVIGATION ACTIVE STATE
// ============================================

document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", () => {
        document.querySelectorAll(".nav-link").forEach(item => {
            item.classList.remove("active");
        });

        link.classList.add("active");
    });
});


// ============================================
// 23. INITIALIZE APPLICATION
// ============================================

checkBackendConnection();

restoreSession();

setInterval(() => {
    const page = getCurrentPage();

    if (page === "admin-dashboard.html") {
        updateDashboardStatistics();
    }
}, 5000);
