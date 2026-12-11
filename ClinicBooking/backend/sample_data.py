"""Sample data shared by init_db.py and the upgrade routine."""

USERS = [
    ("Admin", "admin@clinic.com", "admin123", "admin"),
    ("Dr. Ahmed Hassan", "ahmed@clinic.com", "doctor123", "doctor"),
    ("Dr. Sara Ali", "sara@clinic.com", "doctor123", "doctor"),
    ("Dr. Omar Khaled", "omar@clinic.com", "doctor123", "doctor"),
    ("Mona Samir", "mona@patient.com", "patient123", "patient"),
    ("Youssef Adel", "youssef@patient.com", "patient123", "patient"),
]

SPECIALTIES = ["Cardiology", "Dermatology", "Pediatrics", "Dentistry"]

# email -> (specialty, bio, experience years, visit fee)
DOCTORS = {
    "ahmed@clinic.com": ("Cardiology", "Consultant cardiologist, 12 years of experience.", 12, 400),
    "sara@clinic.com": ("Dermatology", "Skin and hair specialist.", 8, 300),
    "omar@clinic.com": ("Pediatrics", "Child healthcare and vaccinations.", 6, 250),
}

# (name, description, specialty, price) - optional extras, no extra time
SERVICES = [
    ("ECG", "Electrocardiogram", "Cardiology", 200),
    ("Echocardiogram", "Ultrasound scan of the heart", "Cardiology", 600),
    ("Stress test", "Heart performance under exercise", "Cardiology", 700),
    ("24-hour Holter monitor", "Continuous heart rhythm recording", "Cardiology", 550),
    ("Blood pressure monitoring", "Ambulatory blood pressure check", "Cardiology", 150),

    ("Skin allergy test", "Patch test for common allergens", "Dermatology", 400),
    ("Mole check", "Dermoscopy examination of moles", "Dermatology", 350),
    ("Laser session", "Single laser treatment session", "Dermatology", 800),
    ("Chemical peel", "Superficial skin peel", "Dermatology", 500),
    ("Skin Follow-up", "Dermatology follow-up", "Dermatology", 150),

    ("Vaccination", "Routine childhood vaccine", "Pediatrics", 250),
    ("Growth and development check", "Height, weight and milestones review", "Pediatrics", 200),
    ("Hearing screening", "Basic hearing test", "Pediatrics", 300),
    ("Allergy screening", "Common allergy panel", "Pediatrics", 350),

    ("Dental X-ray", "Digital dental X-ray", "Dentistry", 150),
    ("Dental Cleaning", "Professional teeth cleaning", "Dentistry", 350),
    ("Teeth whitening", "In-clinic whitening", "Dentistry", 900),
    ("Filling", "Cavity filling", "Dentistry", 400),
    ("Fluoride treatment", "Protective fluoride application", "Dentistry", 200),
]
