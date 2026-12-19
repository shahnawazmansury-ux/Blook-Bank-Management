from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    blood_group = db.Column(db.String(5), default="")
    phone = db.Column(db.String(30), default="")
    city = db.Column(db.String(100), default="")
    role = db.Column(db.String(20), default="user")  # user | admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "blood": self.blood_group or "",
            "phone": self.phone or "",
            "city": self.city or "",
            "role": self.role,
        }


class Inventory(db.Model):
    __tablename__ = "inventory"

    id = db.Column(db.Integer, primary_key=True)
    blood_type = db.Column(db.String(5), unique=True, nullable=False)
    units = db.Column(db.Integer, default=0, nullable=False)

    def to_dict(self):
        return {"blood_type": self.blood_type, "units": self.units}


class BloodBank(db.Model):
    __tablename__ = "blood_banks"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    contact = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(20), default="Active")  # Active | Inactive

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "location": self.location,
            "contact": self.contact,
            "status": self.status,
        }


class Camp(db.Model):
    __tablename__ = "camps"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    date = db.Column(db.Date, nullable=False)
    location = db.Column(db.String(255), nullable=False)
    organizer = db.Column(db.String(150), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "date": self.date.isoformat() if self.date else None,
            "location": self.location,
            "organizer": self.organizer,
        }


class Donation(db.Model):
    __tablename__ = "donations"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(30), default="")
    blood = db.Column(db.String(5), nullable=False)
    age = db.Column(db.Integer, default=0)
    city = db.Column(db.String(100), default="")
    preferred_date = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="Pending")  # Pending | Fulfilled | Rejected
    submitted_at = db.Column(db.Date, default=date.today)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone or "",
            "blood": self.blood,
            "age": self.age,
            "city": self.city or "",
            "preferredDate": self.preferred_date.isoformat() if self.preferred_date else "",
            "notes": self.notes or "",
            "status": self.status,
            "submittedAt": self.submitted_at.isoformat() if self.submitted_at else "",
        }


class Activity(db.Model):
    __tablename__ = "activities"

    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(50), nullable=False)
    details = db.Column(db.String(500), nullable=False)
    date = db.Column(db.Date, default=date.today)
    status = db.Column(db.String(30), default="")

    def to_dict(self):
        return {
            "type": self.type,
            "details": self.details,
            "date": self.date.isoformat() if self.date else "",
            "status": self.status,
        }