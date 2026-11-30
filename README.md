# Invariant Face Recognition System

## Project Overview

The **Invariant Face Recognition System** is a web-based application developed using Python and computer vision technologies. It provides a user interface for face registration and authentication, with backend services to process and manage face recognition operations.

The system combines face detection, face recognition, liveness detection and user authentication to provide an integrated face recognition application.

## Features

- **User Registration:** Register users through the application.
- **Face Registration:** Capture and register facial information for recognition.
- **Face Authentication:** Verify users using face recognition.
- **Face Detection:** Detect faces using computer vision techniques.
- **Liveness Detection:** Perform liveness checks during face authentication.
- **User Authentication:** Support user login and authentication.
- **Admin Dashboard:** Provide administrative features for managing the application.
- **Activity Logging:** Maintain records of relevant application activities.
- **Email Service:** Support email-related authentication functions.

## Technologies Used

| Component | Technologies |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| Computer Vision | OpenCV, NumPy |
| Face Recognition | InsightFace |
| Model Format | ONNX |
| Authentication | JWT, Argon2 |
| API Server | Uvicorn |

## Project Structure

```text
Invariant-Face-Recognition-System/
│
├── backend/
│   ├── app.py
│   ├── database.py
│   ├── create_admin.py
│   ├── migrate_faces.py
│   ├── setup_auth_db.py
│   ├── register_face.py
│   ├── live_face_auth.py
│   ├── recognize_webcam.py
│   │
│   ├── data/
│   ├── models/
│   └── services/
│
├── frontend/
│   ├── index.html
│   ├── admin-dashboard.html
│   ├── css/
│   │   └── styles.css
│   └── js/
│       ├── app.js
│       ├── user.js
│       └── admin.js
│
└── .gitignore
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/yashaswinial/Invariant-Face-Recognition-System.git

cd Invariant-Face-Recognition-System
```

### 2. Create a Python Virtual Environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
cd backend
pip install -r installed_libraries.txt
```

### 4. Configure PostgreSQL

Install PostgreSQL and create a database named:

```sql
CREATE DATABASE invariant_face_db;
```

Create a `.env` file inside the `backend` directory and configure your database connection:

```env
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=invariant_face_db
DB_USER=postgres
DB_PASSWORD=your_local_database_password
```

Add any other application configuration required by the backend services. Keep your actual `.env` file private.

### 5. Initialize the Database

Run the database migration script when using an authorized face-data backup:

```bash
python migrate_faces.py
```

Then initialize the authentication tables:

```bash
python setup_auth_db.py
```

### 6. Create an Administrator Account

```bash
python create_admin.py
```

Follow the prompts to create the administrator account.

### 7. Start the Backend

The FastAPI application is defined in `app.py`. From the backend directory, the expected startup command is:

```bash
uvicorn app:app --reload
```

If the application instance has a different name, adjust the command accordingly.

### 8. Open the Frontend

Open `frontend/index.html` using VS Code Live Server or another local web server.

Make sure the frontend API configuration points to the running backend.

## Project Purpose

The main objective of this project is to develop an integrated face recognition application that combines computer vision, authentication and database management through a web-based interface.

## Privacy and Security

- Use facial data only with the knowledge and permission of the people involved.
- Keep database credentials and secret keys private.
- Do not upload real facial data or private user information to a public repository.
- Use authorized test data when demonstrating the project.

## Future Enhancements

- Cloud deployment.
- Improved recognition performance.
- Enhanced user and administrator management.
- Additional security and authentication improvements.

## Repository

GitHub: https://github.com/yashaswinial/Invariant-Face-Recognition-System

## Project Category

Artificial Intelligence | Computer Vision | Web Development | Face Recognition
