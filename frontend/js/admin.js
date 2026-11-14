"use strict";

/*
 * Invariant Face Recognition System
 * Admin dashboard functionality.
 *
 * Existing app.js is kept unchanged.
 * Liveness information is intentionally excluded from this panel.
 */

const ADMIN_API_URL = "http://127.0.0.1:8000";
const ADMIN_TOKEN_KEY = "invariantFaceToken";

let adminCameraActive = false;
let adminCameraPollTimer = null;
let adminCameraStatusRequest = false;
let adminDashboardInitialized = false;
let currentAdminUserId = null;
/* --------------------------------------------------
   COMMON HELPERS
-------------------------------------------------- */

function adminGetToken() {
    return localStorage.getItem(ADMIN_TOKEN_KEY);
}

function adminSetMessage(elementId, message, type = "") {
    const element = document.getElementById(elementId);

    if (!element) return;

    element.textContent = message;
    element.className = "admin-message";

    if (type) {
        element.classList.add(type);
    }
}

function adminSetText(elementId, value) {
    const element = document.getElementById(elementId);

    if (element) {
        element.textContent =
            value === null || value === undefined || value === ""
                ? "—"
                : String(value);
    }
}

function adminFormatDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString();
}

function adminCreateCell(value) {
    const cell = document.createElement("td");

    // textContent prevents API data from being interpreted as HTML.
    cell.textContent =
        value === null || value === undefined || value === ""
            ? "—"
            : String(value);

    return cell;
}

function adminCreateBadge(value) {
    const badge = document.createElement("span");
    const text = String(value ?? "Unknown");
    const normalized = text.toLowerCase();

    badge.className = "admin-badge";
    badge.textContent = text;

    if (normalized === "admin") {
        badge.classList.add("admin");
    } else if (
        normalized === "active" ||
        normalized === "true" ||
        normalized === "low"
    ) {
        badge.classList.add("active");
    } else if (
        normalized === "inactive" ||
        normalized === "false" ||
        normalized === "high" ||
        normalized === "critical"
    ) {
        badge.classList.add("inactive");
        if (normalized === "high" || normalized === "critical") {
            badge.classList.add("high");
        }
    } else if (normalized === "medium") {
        badge.classList.add("medium");
    }

    return badge;
}

function adminShowTableMessage(tableId, columns, message) {
    const tbody = document.getElementById(tableId);

    if (!tbody) return;

    tbody.replaceChildren();

    const row = document.createElement("tr");
    const cell = document.createElement("td");

    cell.colSpan = columns;
    cell.className = "admin-empty";
    cell.textContent = message;

    row.appendChild(cell);
    tbody.appendChild(row);
}

function adminGetArray(data, propertyName) {
    if (Array.isArray(data)) {
        return data;
    }

    if (data && Array.isArray(data[propertyName])) {
        return data[propertyName];
    }

    return [];
}

/* --------------------------------------------------
   AUTHENTICATED API REQUESTS
-------------------------------------------------- */

async function adminFetch(path, options = {}) {
    const token = adminGetToken();

    if (!token) {
        window.location.replace("index.html");
        throw new Error("Your session has expired. Please log in again.");
    }

    const headers = new Headers(options.headers || {});

    headers.set("Authorization", `Bearer ${token}`);

    if (
        options.body &&
        !(options.body instanceof FormData) &&
        !headers.has("Content-Type")
    ) {
        headers.set("Content-Type", "application/json");
    }

    const response = await fetch(`${ADMIN_API_URL}${path}`, {
        ...options,
        headers
    });

    if (response.status === 401) {
        localStorage.removeItem(ADMIN_TOKEN_KEY);
        window.location.replace("index.html");
        throw new Error("Your session has expired. Please log in again.");
    }

    if (response.status === 403) {
        throw new Error("Access denied. Administrator permission is required.");
    }

    const contentType = response.headers.get("content-type") || "";

    let data = null;

    if (contentType.includes("application/json")) {
        data = await response.json();
    } else {
        const text = await response.text();
        data = text ? { detail: text } : null;
    }

    if (!response.ok) {
        const message =
            data?.detail ||
            data?.message ||
            `Request failed with status ${response.status}.`;

        throw new Error(message);
    }

    return data;
}

/* --------------------------------------------------
   VERIFY ADMIN SESSION
-------------------------------------------------- */


async function verifyAdminAccess() {
    const token = adminGetToken();

    if (!token) {
        window.location.replace("index.html");
        return false;
    }

    try {
        // /api/auth/me returns { status, user: { ... } }
        const meData = await adminFetch("/api/auth/me");
        const user = meData?.user ?? meData;

        console.log("Current logged-in user:", user);
        console.log("Current user role:", user?.role);

        const role = String(user?.role || "").trim().toUpperCase();
        currentAdminUserId = Number(user.user_id ?? user.id);

        if (role !== "ADMIN") {
            console.error("Admin access denied. Received role:", role);
            window.location.replace("user-dashboard.html");
            return false;
        }

        const name =
            user.name ||
            user.full_name ||
            user.email ||
            "Administrator";

        adminSetText("adminName", name);
        adminSetText("adminAvatar", name.charAt(0).toUpperCase());

        await initializeAdminDashboard();

        return true;
    } catch (error) {
        console.error("Admin verification failed:", error);

        adminSetMessage(
            "adminMessage",
            `Unable to verify administrator access: ${error.message}`,
            "error"
        );

        return false;
    }
}

/* --------------------------------------------------
   INITIALIZE ALL FIVE FEATURES
-------------------------------------------------- */

async function initializeAdminDashboard() {
    if (adminDashboardInitialized) return;

    adminDashboardInitialized = true;

    await Promise.allSettled([
        loadAdminStatistics(),
        loadAdminUsers(),
        loadAdminFaces(),
        loadAdminSecurityEvents()
    ]);
}

/* --------------------------------------------------
   FEATURE 1: OVERVIEW
-------------------------------------------------- */

async function loadAdminStatistics() {
    adminSetMessage("adminMessage", "Loading dashboard statistics...");

    try {
        const data = await adminFetch("/api/dashboard/stats");

        adminSetText(
            "totalUsers",
            data.totalUsers ?? data.total_users
        );

        adminSetText(
            "successfulRecognitions",
            data.successfulRecognitions ??
                data.successful_recognitions
        );

        adminSetText(
            "unknownAttempts",
            data.unknownAttempts ?? data.unknown_attempts
        );

        adminSetText(
            "todayActivity",
            data.todayActivity ?? data.today_activity
        );

        adminSetMessage(
            "adminMessage",
            "Dashboard statistics loaded.",
            "success"
        );
    } catch (error) {
        adminSetMessage(
            "adminMessage",
            `Statistics unavailable: ${error.message}`,
            "error"
        );
    }
}

/* --------------------------------------------------
   DELETE REGISTERED USER ACCOUNT
-------------------------------------------------- */

async function deleteAdminUser(userId, userName, button) {
    const id = Number(userId);

    if (!Number.isSafeInteger(id) || id <= 0) {
        adminSetMessage(
            "usersMessage",
            "Invalid user ID.",
            "error"
        );
        return;
    }

    // Prevent deleting the currently logged-in administrator.
    if (id === currentAdminUserId) {
        adminSetMessage(
            "usersMessage",
            "You cannot delete your own account.",
            "error"
        );
        return;
    }

    const confirmed = window.confirm(
        `Are you sure you want to delete "${userName}"?\n\n` +
        "This will permanently delete the account and its associated face records."
    );

    if (!confirmed) return;

    const originalText = button.textContent;

    button.disabled = true;
    button.textContent = "Deleting...";

    adminSetMessage(
        "usersMessage",
        `Deleting account: ${userName}...`
    );

    try {
        const result = await adminFetch(
            `/api/admin/users/${id}`,
            {
                method: "DELETE"
            }
        );

        adminSetMessage(
            "usersMessage",
            result.message || "User account deleted successfully.",
            "success"
        );

        // Refresh all information affected by account deletion.
        await Promise.allSettled([
            loadAdminUsers(),
            loadAdminFaces(),
            loadAdminStatistics(),
            loadAdminSecurityEvents()
        ]);

    } catch (error) {
        adminSetMessage(
            "usersMessage",
            `Unable to delete user: ${error.message}`,
            "error"
        );

        button.disabled = false;
        button.textContent = originalText;
    }
}
/* --------------------------------------------------
   FEATURE 2: USER MANAGEMENT
-------------------------------------------------- */

async function loadAdminUsers() {
    const tableId = "adminUsersTable";

    adminSetMessage("usersMessage", "Loading users...");

    try {
        const data = await adminFetch("/api/admin/users");
        const users = adminGetArray(data, "users");
        const tbody = document.getElementById(tableId);

        if (!tbody) return;

        tbody.replaceChildren();

        if (users.length === 0) {
            adminShowTableMessage(
                tableId,
                6,
                "No registered users found."
            );

            adminSetMessage(
                "usersMessage",
                "No users are available."
            );

            return;
        }

        users.forEach(user => {
            const row = document.createElement("tr");

            row.appendChild(
                adminCreateCell(user.user_id ?? user.id)
            );

            row.appendChild(
                adminCreateCell(
                    user.name ?? user.full_name
                )
            );

            row.appendChild(
                adminCreateCell(user.email)
            );

            const roleCell = document.createElement("td");
            roleCell.appendChild(
                adminCreateBadge(user.role)
            );
            row.appendChild(roleCell);

            const activeValue =
                user.active ??
                user.is_active ??
                user.status;

            let statusText;

            if (typeof activeValue === "boolean") {
                statusText = activeValue ? "Active" : "Inactive";
            } else if (activeValue === null || activeValue === undefined) {
                statusText = "Unknown";
            } else {
                statusText = String(activeValue);
            }

            const statusCell = document.createElement("td");
            statusCell.appendChild(adminCreateBadge(statusText));
            row.appendChild(statusCell);

            row.appendChild(
    adminCreateCell(
        adminFormatDate(
            user.created_at ?? user.createdAt
        )
    )
);

// Action column
const actionCell = document.createElement("td");

const userId = Number(user.user_id ?? user.id);
const userName = user.name ?? user.full_name ?? "Unknown User";

const deleteButton = document.createElement("button");

deleteButton.type = "button";
deleteButton.className = "admin-button delete-user";
deleteButton.textContent = "Delete";

// Do not allow the administrator to delete their own account.
if (userId === currentAdminUserId) {
    deleteButton.textContent = "Current Account";
    deleteButton.disabled = true;
    deleteButton.title = "You cannot delete your own account.";
} else {
    deleteButton.addEventListener("click", () => {
        deleteAdminUser(userId, userName, deleteButton);
    });
}

actionCell.appendChild(deleteButton);
row.appendChild(actionCell);

tbody.appendChild(row);
        });

        adminSetMessage(
            "usersMessage",
            `Loaded ${users.length} user record(s).`,
            "success"
        );
    } catch (error) {
        adminShowTableMessage(
            tableId,
            6,
            "Unable to load users."
        );

        adminSetMessage(
            "usersMessage",
            `User loading failed: ${error.message}`,
            "error"
        );
    }
}

/* --------------------------------------------------
   FEATURE 3: LIVE RECOGNITION
   No liveness display or liveness status processing.
-------------------------------------------------- */

function setAdminCameraPlaceholder(message) {
    const placeholder = document.getElementById("cameraPlaceholder");
    const feed = document.getElementById("cameraFeed");

    if (placeholder) {
        placeholder.textContent = message;
        placeholder.style.display = "flex";
    }

    if (feed) {
        feed.style.display = "none";
        feed.removeAttribute("src");
    }
}

function setAdminCameraButtons(active) {
    const startButton = document.getElementById("startRecognition");
    const stopButton = document.getElementById("stopRecognition");

    if (startButton) {
        startButton.disabled = active;
    }

    if (stopButton) {
        stopButton.disabled = !active;
    }
}

function setAdminCameraFeed() {
    const feed = document.getElementById("cameraFeed");
    const placeholder = document.getElementById("cameraPlaceholder");

    if (!feed) return;

    // Use the existing backend stream endpoint.
    // The timestamp prevents the browser from reusing a cached image.
    feed.src =
        `${ADMIN_API_URL}/api/camera/stream?t=${Date.now()}`;

    feed.style.display = "block";

    if (placeholder) {
        placeholder.style.display = "none";
    }

    feed.onerror = () => {
        if (adminCameraActive) {
            adminSetMessage(
                "appMessage",
                "The camera stream is unavailable. Check the backend.",
                "error"
            );
        }
    };

    feed.onload = () => {
        if (placeholder) {
            placeholder.style.display = "none";
        }
    };
}

async function startAdminRecognition() {
    if (adminCameraActive) return;

    adminSetMessage("appMessage", "Starting recognition...");

    try {
        await adminFetch("/api/camera/start", {
            method: "POST"
        });

        adminCameraActive = true;
        setAdminCameraButtons(true);
        setAdminCameraFeed();

        adminSetText("recognitionStatus", "Recognition active");

        adminSetMessage(
            "appMessage",
            "Recognition started.",
            "success"
        );

        await pollAdminCameraStatus();

        if (adminCameraPollTimer) {
            clearInterval(adminCameraPollTimer);
        }

        adminCameraPollTimer = setInterval(
            pollAdminCameraStatus,
            1000
        );
    } catch (error) {
        adminCameraActive = false;
        setAdminCameraButtons(false);
        setAdminCameraPlaceholder(
            "Unable to start the camera."
        );

        adminSetText(
            "recognitionStatus",
            "Recognition stopped"
        );

        adminSetMessage(
            "appMessage",
            `Could not start recognition: ${error.message}`,
            "error"
        );
    }
}

async function stopAdminRecognition() {
    if (adminCameraPollTimer) {
        clearInterval(adminCameraPollTimer);
        adminCameraPollTimer = null;
    }

    adminCameraActive = false;
    setAdminCameraButtons(false);

    try {
        await adminFetch("/api/camera/stop", {
            method: "POST"
        });

        adminSetMessage(
            "appMessage",
            "Recognition stopped.",
            "success"
        );
    } catch (error) {
        adminSetMessage(
            "appMessage",
            `Camera stop request: ${error.message}`,
            "error"
        );
    } finally {
        setAdminCameraPlaceholder(
            "Camera stopped. Start recognition to view the stream."
        );

        adminSetText(
            "recognitionStatus",
            "Recognition stopped"
        );
    }
}

async function pollAdminCameraStatus() {
    if (!adminCameraActive || adminCameraStatusRequest) {
        return;
    }

    adminCameraStatusRequest = true;

    try {
        const data = await adminFetch("/api/camera/status");

        /*
         * Map the backend's existing response fields.
         * Liveness fields are intentionally ignored.
         */

        const recognized =
            data.recognized_name ??
            data.recognizedName ??
            data.name ??
            data.identity;

        const similarity =
            data.similarity_score ??
            data.similarityScore ??
            data.similarity;

        const status =
            data.recognition_status ??
            data.recognitionStatus ??
            data.status;

        if (recognized !== undefined && recognized !== null) {
            adminSetText("recognizedName", recognized);
        }

        if (similarity !== undefined && similarity !== null) {
            let score = similarity;

            if (typeof score === "number") {
                score = score <= 1
                    ? `${(score * 100).toFixed(2)}%`
                    : `${score.toFixed(2)}%`;
            }

            adminSetText("similarityScore", score);
        }

        if (status !== undefined && status !== null) {
            adminSetText("recognitionStatus", status);
        } else if (recognized) {
            adminSetText("recognitionStatus", "Recognition result received");
        }
    } catch (error) {
        if (adminCameraActive) {
            adminSetMessage(
                "appMessage",
                `Unable to retrieve recognition status: ${error.message}`,
                "error"
            );
        }
    } finally {
        adminCameraStatusRequest = false;
    }
}

function clearAdminRecognition() {
    adminSetText("recognitionStatus", "Waiting for recognition");
    adminSetText("recognizedName", "—");
    adminSetText("similarityScore", "—");

    adminSetMessage(
        "appMessage",
        "Recognition results cleared."
    );
}

/* --------------------------------------------------
   FEATURE 4: FACE DATABASE
-------------------------------------------------- */

async function loadAdminFaces() {
    const tableId = "adminFacesTable";

    adminSetMessage("facesMessage", "Loading face records...");

    try {
        const data = await adminFetch("/api/admin/faces");
        const faces = adminGetArray(data, "faces");
        const tbody = document.getElementById(tableId);

        if (!tbody) return;

        tbody.replaceChildren();

        if (faces.length === 0) {
            adminShowTableMessage(
                tableId,
                5,
                "No registered face records found."
            );

            adminSetMessage(
                "facesMessage",
                "No face records are available."
            );

            return;
        }

        faces.forEach(face => {
            const row = document.createElement("tr");

            row.appendChild(
                adminCreateCell(
                    face.person_id ?? face.id
                )
            );

            row.appendChild(
                adminCreateCell(face.name)
            );

            row.appendChild(
                adminCreateCell(face.user_id)
            );

            row.appendChild(
                adminCreateCell(
                    adminFormatDate(
                        face.registered_at ??
                        face.created_at
                    )
                )
            );

            row.appendChild(
                adminCreateCell(
                    face.sample_count ?? face.samples
                )
            );

            tbody.appendChild(row);
        });

        adminSetMessage(
            "facesMessage",
            `Loaded ${faces.length} face record(s).`,
            "success"
        );
    } catch (error) {
        adminShowTableMessage(
            tableId,
            5,
            "Unable to load face records."
        );

        adminSetMessage(
            "facesMessage",
            `Face database loading failed: ${error.message}`,
            "error"
        );
    }
}

/* --------------------------------------------------
   FEATURE 5: SECURITY MONITORING
-------------------------------------------------- */

async function loadAdminSecurityEvents() {
    const tableId = "adminSecurityTable";

    adminSetMessage(
        "securityMessage",
        "Loading security events..."
    );

    try {
        const data = await adminFetch(
            "/api/admin/security/events"
        );

        const events = adminGetArray(data, "events");
        const tbody = document.getElementById(tableId);

        if (!tbody) return;

        tbody.replaceChildren();

        if (events.length === 0) {
            adminShowTableMessage(
                tableId,
                4,
                "No security events found."
            );

            adminSetMessage(
                "securityMessage",
                "No security events are available."
            );

            return;
        }

        events.forEach(event => {
            const row = document.createElement("tr");

            row.appendChild(
                adminCreateCell(
                    adminFormatDate(
                        event.timestamp ??
                        event.created_at ??
                        event.event_time
                    )
                )
            );

            row.appendChild(
                adminCreateCell(
                    event.event_type ??
                    event.eventType ??
                    event.type ??
                    event.action
                )
            );

            const severityCell = document.createElement("td");

            severityCell.appendChild(
                adminCreateBadge(
                    event.severity ?? event.risk_level
                )
            );

            row.appendChild(severityCell);

            row.appendChild(
                adminCreateCell(
                    event.details ??
                    event.description ??
                    event.message
                )
            );

            tbody.appendChild(row);
        });

        adminSetMessage(
            "securityMessage",
            `Loaded ${events.length} security event(s).`,
            "success"
        );
    } catch (error) {
        adminShowTableMessage(
            tableId,
            4,
            "Unable to load security events."
        );

        adminSetMessage(
            "securityMessage",
            `Security event loading failed: ${error.message}`,
            "error"
        );
    }
}

/* --------------------------------------------------
   NAVIGATION
-------------------------------------------------- */

function setupAdminNavigation() {
    const links = document.querySelectorAll(".admin-nav a");

    links.forEach(link => {
        link.addEventListener("click", () => {
            links.forEach(item => item.classList.remove("active"));
            link.classList.add("active");
        });
    });
}

/* --------------------------------------------------
   EVENT LISTENERS
-------------------------------------------------- */

function setupAdminEventListeners() {
    document.getElementById("refreshUsers")
        ?.addEventListener("click", loadAdminUsers);

    document.getElementById("refreshFaces")
        ?.addEventListener("click", loadAdminFaces);

    document.getElementById("refreshSecurity")
        ?.addEventListener("click", loadAdminSecurityEvents);

    document.getElementById("startRecognition")
        ?.addEventListener("click", startAdminRecognition);

    document.getElementById("stopRecognition")
        ?.addEventListener("click", stopAdminRecognition);

    document.getElementById("clearRecognition")
        ?.addEventListener("click", clearAdminRecognition);

    document.getElementById("logoutButton")
        ?.addEventListener("click", adminLogout);

    setupAdminNavigation();

    setAdminCameraButtons(false);
}

/* --------------------------------------------------
   LOGOUT
-------------------------------------------------- */

function adminLogout() {
    if (!window.confirm("Are you sure you want to log out?")) return;

    if (adminCameraPollTimer) {
        clearInterval(adminCameraPollTimer);
        adminCameraPollTimer = null;
    }

    // Fire-and-forget: a slow camera shutdown must never block logout.
    try {
        fetch(`${ADMIN_API_URL}/api/camera/stop`, {
            method: "POST",
            keepalive: true
        }).catch(() => {});
    } catch (error) {
        console.warn("Could not stop camera during logout:", error);
    }

    localStorage.removeItem(ADMIN_TOKEN_KEY);
    window.location.replace("index.html");
}

/* --------------------------------------------------
   STARTUP
-------------------------------------------------- */

document.addEventListener("DOMContentLoaded", async () => {
    setupAdminEventListeners();
    await verifyAdminAccess();
});

/*
 * Stop polling when leaving this page.
 */
window.addEventListener("beforeunload", () => {
    if (adminCameraPollTimer) {
        clearInterval(adminCameraPollTimer);
    }
});