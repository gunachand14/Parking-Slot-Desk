# 🚗 Parking Slot Desk

A **Hostel Parking Management System** developed using Python, Flask, and SQLite. The application digitizes hostel parking operations by providing automated parking slot allocation, vehicle tracking, parking fee calculation, and administrative controls.

The system follows a first-come, first-served parking mechanism, ensuring that vehicles are assigned only to available slots while maintaining a proper record of parking history.

## 📌 Project Overview

Managing hostel parking manually can lead to problems such as unauthorized parking, slot conflicts, difficulty identifying vehicle owners, and inaccurate parking fee calculations.

**Parking Slot Desk** addresses these challenges through a simple web-based application with two primary interfaces:

- **User Side:** Allows users to park vehicles, receive slot assignments, register vehicle exits, and view currently parked vehicles.
- **Manager Side:** Allows administrators to manage parking slots, monitor slot availability, and maintain parking operations.

The application also includes a summary dashboard that displays parking statistics and total fees collected.

## ✨ Features

### 👤 User Side
- Register a vehicle using its vehicle number and owner's name.
- Automatically allocate an available parking slot.
- Prevent vehicles from being parked more than once simultaneously.
- Register vehicle exits and calculate parking fees.
- View all currently parked vehicles and their assigned slots.

### 🛠️ Manager Side
- Add new parking slots with custom labels.
- Delete parking slots that have no parking history.
- View available and occupied parking slots.
- Monitor parking slot availability.

### 📊 Summary Dashboard
- View the number of currently available parking slots.
- Calculate and display total parking fees collected.
- Generate summaries using SQL aggregate functions.

### 💰 Parking Fee Calculation

The application supports different parking rates based on vehicle type:

| Vehicle Type | Hourly Rate |
|---|---:|
| Two-Wheeler | ₹10 |
| Car | ₹20 |

**Fee Calculation Rule:**

Parking duration is rounded up to the next complete hour.

`Parking Fee = Billed Hours × Hourly Rate`

For example:
- 30 minutes = 1 hour
- 60 minutes = 1 hour
- 61 minutes = 2 hours
- 120 minutes = 2 hours

## 🧰 Technologies Used

| Technology | Purpose |
|---|---|
| Python | Core application logic |
| Flask | Web application framework |
| SQLite | Database management |
| HTML | Webpage structure |
| CSS | User interface styling |
| SQL | Database operations and summary calculations |

## 🗄️ Database Design

The application uses an SQLite database named `parking.db` with two primary tables.

### 1. Slots Table

Stores information about all parking slots.

| Column | Description |
|---|---|
| slot_id | Unique parking slot identifier |
| label | Parking slot name or label |
| occupied | Indicates whether the slot is occupied (0 or 1) |

### 2. Parkings Table

Maintains vehicle parking records and transaction history.

| Column | Description |
|---|---|
| park_id | Unique parking record identifier |
| slot_id | Reference to the assigned parking slot |
| vehicle_no | Vehicle registration number |
| owner | Vehicle owner's name |
| vehicle_type | Type of vehicle |
| in_time | Vehicle entry timestamp |
| out_time | Vehicle exit timestamp |
| fee | Calculated parking fee |

The database also uses constraints and partial unique indexes to prevent duplicate active vehicle entries and multiple vehicles occupying the same slot.

## 🔐 Important System Logic

The application incorporates several safeguards to ensure reliable parking operations:

1. **Guarded Slot Allocation:** A parking slot is assigned only when its occupied status is 0. A conditional SQL UPDATE ensures that an already occupied slot cannot be allocated again.

2. **Prevention of Double Parking:** A vehicle cannot have multiple active parking records simultaneously.

3. **Automatic Fee Calculation:** Parking duration is calculated using entry and exit timestamps, with partial hours rounded up.

4. **Parking History Protection:** A parking slot cannot be deleted if it has existing parking history.

5. **Database Transactions:** Slot allocation uses an immediate database transaction to maintain consistency during parking operations.

## 📁 Project Structure

```text
parking-slot-desk/
│
├── app.py                  # Flask application and routes
├── python_app.py           # Main application entry point
├── parking.py              # Database operations and parking logic
├── parking.db              # SQLite database
├── requirements.txt        # Python dependencies
├── README.md               # Project documentation
├── test_parking.py         # Application tests
│
├── static/
│   └── style.css           # Application styling
│
└── templates/
    ├── base.html
    ├── user.html
    ├── manager.html
    └── summary.html
```

## ⚙️ Installation and Setup

### Prerequisites

- Python 3 installed on your system.
- pip (Python package manager).
- Git (optional, for cloning the repository).

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR-USERNAME/parking-slot-desk.git
```

Navigate to the project directory:

```bash
cd parking-slot-desk
```

### Step 2: Create a Virtual Environment

```bash
python3 -m venv .venv
```

Activate the virtual environment.

**macOS / Linux:**

```bash
source .venv/bin/activate
```

**Windows:**

```bash
.venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Run the Application

```bash
python python_app.py
```

Alternatively:

```bash
python app.py
```

### Step 5: Open the Application

Open your web browser and navigate to:

```text
http://127.0.0.1:5000
```

The Parking Slot Desk application should now be running locally.

## 🧪 Testing

The project includes automated unit and integration tests to verify important parking operations.

Run the test suite using:

```bash
python -m unittest -v test_parking.py
```

The tests cover parking-related functionality, including slot allocation and fee calculation.

## 🎯 Project Objective

The primary objective of this project is to demonstrate how Python programming, web development, relational database management, and SQL operations can be integrated to solve a practical hostel management problem.

The application emphasizes database consistency, reliable parking allocation, automated calculations, and a user-friendly interface.

## 👨‍💻 Project Information

**Project Name:** Parking Slot Desk  
**Project Type:** Academic Course Project  
**Domain:** Web Development / Database Management Systems  
**Backend:** Python and Flask  
**Database:** SQLite  

---

*Developed as part of an academic project to implement a practical, database-driven hostel parking management solution.*
