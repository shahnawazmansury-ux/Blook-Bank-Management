"""
BloodVault — Flask + MySQL Backend
Run:  python app.py
API base: http://127.0.0.1:5000/api
"""

from datetime import datetime, date, timedelta
from functools import wraps
import jwt

from flask import Flask, request, jsonify
from flask_cors import CORS

from config import Config
from models import db, User, Inventory, BloodBank, Camp, Donation, Activity

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

app = Flask(__name__)
app.config.from_object(Config)
CORS(app, supports_credentials=True)
db.init_app(app)


# ───────────────────────── Auth helpers ─────────────────────────

def create_token(user: User) -> str:
    payload = {
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.name,
        "exp": datetime.utcnow() + timedelta(hours=Config.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, Config.JWT_SECRET, algorithm="HS256")


def decode_token(token: str):
    try:
        return jwt.decode(token, Config.JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def get_current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    data = decode_token(auth[7:])
    if not data:
        return None
    return User.query.get(data["user_id"])


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        return f(user, *args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user.role != "admin":
            return jsonify({"error": "Admin access only"}), 403
        return f(user, *args, **kwargs)
    return wrapper


def add_activity(atype: str, details: str, status: str = ""):
    act = Activity(type=atype, details=details, date=date.today(), status=status)
    db.session.add(act)
    db.session.commit()


# ───────────────────────── Auth routes ─────────────────────────

@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    blood = (data.get("blood") or "").strip()

    if not name or not email or not password:
        return jsonify({"error": "Name, email and password are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 400
    if email == "admin@bloodvault.com":
        return jsonify({"error": "This email is reserved"}), 400

    user = User(name=name, email=email, blood_group=blood, role="user")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    add_activity("Registration", f"New donor registered: {name}", "Active")
    token = create_token(user)
    return jsonify({
        "message": "Account created successfully",
        "token": token,
        "user": user.to_dict(),
    }), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "user").lower()

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    # Admin login
    if role == "admin":
        user = User.query.filter_by(email=email, role="admin").first()
        if not user or not user.check_password(password):
            return jsonify({"error": "Invalid admin credentials"}), 401
        token = create_token(user)
        return jsonify({"token": token, "user": user.to_dict()})

    # Regular user — block admin email
    if email == "admin@bloodvault.com":
        return jsonify({"error": "Invalid credentials"}), 401

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid credentials"}), 401
    if user.role == "admin":
        return jsonify({"error": "Please login as Admin"}), 401

    token = create_token(user)
    return jsonify({"token": token, "user": user.to_dict()})


@app.route("/api/auth/me", methods=["GET"])
@login_required
def me(user):
    return jsonify({"user": user.to_dict()})


# ───────────────────────── Dashboard / Stats ─────────────────────────

@app.route("/api/stats", methods=["GET"])
@login_required
def stats(user):
    total_units = sum(i.units for i in Inventory.query.all())
    active_banks = BloodBank.query.filter_by(status="Active").count()
    upcoming_camps = Camp.query.count()
    registered_donors = User.query.filter_by(role="user").count()
    pending_donations = Donation.query.filter_by(status="Pending").count()

    result = {
        "totalUnits": total_units,
        "activeBanks": active_banks,
        "upcomingCamps": upcoming_camps,
        "registeredDonors": registered_donors,
    }
    if user.role == "admin":
        result["pendingDonations"] = pending_donations
    return jsonify(result)


@app.route("/api/activities", methods=["GET"])
@login_required
def activities(user):
    items = Activity.query.order_by(Activity.id.desc()).limit(20).all()
    return jsonify([a.to_dict() for a in items])


# ───────────────────────── Inventory ─────────────────────────

@app.route("/api/inventory", methods=["GET"])
@login_required
def get_inventory(user):
    rows = Inventory.query.all()
    inv = {r.blood_type: r.units for r in rows}
    # Ensure all types exist
    for t in BLOOD_TYPES:
        inv.setdefault(t, 0)
    return jsonify(inv)


@app.route("/api/inventory", methods=["PUT"])
@admin_required
def update_inventory(user):
    data = request.get_json() or {}
    for blood_type in BLOOD_TYPES:
        if blood_type in data:
            units = max(0, int(data[blood_type] or 0))
            row = Inventory.query.filter_by(blood_type=blood_type).first()
            if row:
                row.units = units
            else:
                db.session.add(Inventory(blood_type=blood_type, units=units))
    db.session.commit()
    add_activity("Inventory", "Inventory updated by admin", "Completed")
    return jsonify({"message": "Inventory updated successfully"})


# ───────────────────────── Blood Banks ─────────────────────────

@app.route("/api/banks", methods=["GET"])
@login_required
def list_banks(user):
    banks = BloodBank.query.order_by(BloodBank.id).all()
    return jsonify([b.to_dict() for b in banks])


@app.route("/api/banks", methods=["POST"])
@admin_required
def create_bank(user):
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    location = (data.get("location") or "").strip()
    contact = (data.get("contact") or "").strip()
    status = data.get("status") or "Active"
    if not name or not location or not contact:
        return jsonify({"error": "Name, location and contact required"}), 400
    bank = BloodBank(name=name, location=location, contact=contact, status=status)
    db.session.add(bank)
    db.session.commit()
    return jsonify(bank.to_dict()), 201


@app.route("/api/banks/<int:bank_id>", methods=["PUT"])
@admin_required
def update_bank(user, bank_id):
    bank = BloodBank.query.get_or_404(bank_id)
    data = request.get_json() or {}
    bank.name = (data.get("name") or bank.name).strip()
    bank.location = (data.get("location") or bank.location).strip()
    bank.contact = (data.get("contact") or bank.contact).strip()
    bank.status = data.get("status") or bank.status
    db.session.commit()
    return jsonify(bank.to_dict())


@app.route("/api/banks/<int:bank_id>", methods=["DELETE"])
@admin_required
def delete_bank(user, bank_id):
    bank = BloodBank.query.get_or_404(bank_id)
    db.session.delete(bank)
    db.session.commit()
    return jsonify({"message": "Blood bank deleted"})


# ───────────────────────── Camps ─────────────────────────

@app.route("/api/camps", methods=["GET"])
@login_required
def list_camps(user):
    camps = Camp.query.order_by(Camp.date).all()
    return jsonify([c.to_dict() for c in camps])


@app.route("/api/camps", methods=["POST"])
@admin_required
def create_camp(user):
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    date_str = data.get("date") or ""
    location = (data.get("location") or "").strip()
    organizer = (data.get("organizer") or "").strip()
    if not name or not date_str or not location or not organizer:
        return jsonify({"error": "All fields required"}), 400
    try:
        camp_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Invalid date format (YYYY-MM-DD)"}), 400
    camp = Camp(name=name, date=camp_date, location=location, organizer=organizer)
    db.session.add(camp)
    db.session.commit()
    add_activity("Camp", f"New camp scheduled: {name}", "Upcoming")
    return jsonify(camp.to_dict()), 201


@app.route("/api/camps/<int:camp_id>", methods=["PUT"])
@admin_required
def update_camp(user, camp_id):
    camp = Camp.query.get_or_404(camp_id)
    data = request.get_json() or {}
    camp.name = (data.get("name") or camp.name).strip()
    if data.get("date"):
        try:
            camp.date = datetime.strptime(data["date"], "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"error": "Invalid date"}), 400
    camp.location = (data.get("location") or camp.location).strip()
    camp.organizer = (data.get("organizer") or camp.organizer).strip()
    db.session.commit()
    return jsonify(camp.to_dict())


@app.route("/api/camps/<int:camp_id>", methods=["DELETE"])
@admin_required
def delete_camp(user, camp_id):
    camp = Camp.query.get_or_404(camp_id)
    db.session.delete(camp)
    db.session.commit()
    return jsonify({"message": "Camp deleted"})


# ───────────────────────── Users (admin) ─────────────────────────

@app.route("/api/users", methods=["GET"])
@admin_required
def list_users(user):
    users = User.query.filter_by(role="user").order_by(User.id).all()
    return jsonify([u.to_dict() for u in users])


@app.route("/api/users/<int:user_id>", methods=["DELETE"])
@admin_required
def delete_user(user, user_id):
    target = User.query.get_or_404(user_id)
    if target.role == "admin":
        return jsonify({"error": "Cannot delete admin"}), 400
    db.session.delete(target)
    db.session.commit()
    return jsonify({"message": "User deleted"})


# ───────────────────────── Donations ─────────────────────────

@app.route("/api/donations", methods=["GET"])
@admin_required
def list_donations(user):
    status = request.args.get("status")
    q = Donation.query.order_by(Donation.id.desc())
    if status and status != "all":
        q = q.filter_by(status=status)
    return jsonify([d.to_dict() for d in q.all()])


@app.route("/api/donations", methods=["POST"])
@login_required
def submit_donation(user):
    data = request.get_json() or {}
    name = (data.get("name") or user.name).strip()
    email = (data.get("email") or user.email).strip().lower()
    phone = (data.get("phone") or "").strip()
    blood = (data.get("blood") or "").strip()
    age = int(data.get("age") or 0)
    city = (data.get("city") or "").strip()
    preferred_date_str = data.get("preferredDate") or data.get("preferred_date") or ""
    notes = (data.get("notes") or "").strip()

    if not blood or blood not in BLOOD_TYPES:
        return jsonify({"error": "Valid blood group required"}), 400
    if age < 18 or age > 65:
        return jsonify({"error": "Age must be between 18 and 65"}), 400

    preferred_date = None
    if preferred_date_str:
        try:
            preferred_date = datetime.strptime(preferred_date_str, "%Y-%m-%d").date()
        except ValueError:
            pass

    # Auto-create / update user profile details if missing
    if not User.query.filter_by(email=email).first() and email != user.email:
        new_u = User(name=name, email=email, blood_group=blood, phone=phone, city=city, role="user")
        new_u.set_password("changeme123")  # placeholder
        db.session.add(new_u)

    donation = Donation(
        name=name,
        email=email,
        phone=phone,
        blood=blood,
        age=age,
        city=city,
        preferred_date=preferred_date,
        notes=notes,
        status="Pending",
        submitted_at=date.today(),
        user_id=user.id,
    )
    db.session.add(donation)
    db.session.commit()

    add_activity(
        "Donation",
        f"{blood} donation request by {name} — awaiting admin",
        "Pending",
    )
    return jsonify({
        "message": "Thank you! Your donation request is pending admin approval.",
        "donation": donation.to_dict(),
    }), 201


@app.route("/api/donations/<int:donation_id>/fulfill", methods=["POST"])
@admin_required
def fulfill_donation(user, donation_id):
    d = Donation.query.get_or_404(donation_id)
    if d.status != "Pending":
        return jsonify({"error": "Only pending donations can be fulfilled"}), 400

    d.status = "Fulfilled"
    inv = Inventory.query.filter_by(blood_type=d.blood).first()
    if inv:
        inv.units += 1
    else:
        db.session.add(Inventory(blood_type=d.blood, units=1))
    db.session.commit()

    add_activity("Donation", f"{d.blood} unit fulfilled from {d.name}", "Fulfilled")
    return jsonify({
        "message": f"Donation fulfilled — 1 unit of {d.blood} added to inventory",
        "donation": d.to_dict(),
    })


@app.route("/api/donations/<int:donation_id>/reject", methods=["POST"])
@admin_required
def reject_donation(user, donation_id):
    d = Donation.query.get_or_404(donation_id)
    if d.status != "Pending":
        return jsonify({"error": "Only pending donations can be rejected"}), 400
    d.status = "Rejected"
    db.session.commit()
    add_activity("Donation", f"{d.blood} donation rejected for {d.name}", "Rejected")
    return jsonify({"message": "Donation request rejected", "donation": d.to_dict()})


# ───────────────────────── Health & Init ─────────────────────────

@app.route("/api/health", methods=["GET"])
def health():
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


def seed_database():
    """Create tables and insert initial data if empty."""
    db.create_all()

    # Admin account
    if not User.query.filter_by(email="admin@bloodvault.com").first():
        admin = User(
            name="Admin",
            email="admin@bloodvault.com",
            blood_group="",
            role="admin",
        )
        admin.set_password("admin@123")
        db.session.add(admin)

    # Inventory
    if Inventory.query.count() == 0:
        defaults = {
            "A+": 48, "A-": 12, "B+": 35, "B-": 8,
            "AB+": 15, "AB-": 5, "O+": 62, "O-": 18,
        }
        for bt, units in defaults.items():
            db.session.add(Inventory(blood_type=bt, units=units))

    # Blood banks
    if BloodBank.query.count() == 0:
        banks = [
            ("City Central Blood Bank", "Andheri East, Mumbai", "+91 22 1234 5678", "Active"),
            ("Red Cross Blood Centre", "Connaught Place, Delhi", "+91 11 9876 5432", "Active"),
            ("Lifeline Blood Bank", "Koramangala, Bangalore", "+91 80 4567 8901", "Active"),
            ("Hope Blood Services", "Banjara Hills, Hyderabad", "+91 40 2345 6789", "Inactive"),
        ]
        for name, loc, contact, status in banks:
            db.session.add(BloodBank(name=name, location=loc, contact=contact, status=status))

    # Camps
    if Camp.query.count() == 0:
        camps = [
            ("College Campus Drive", "2026-10-05", "IIT Bombay, Mumbai", "NSS Unit"),
            ("Corporate Wellness Camp", "2026-10-12", "Tech Park, Pune", "Infosys CSR"),
            ("Community Health Fair", "2026-10-20", "Saket, New Delhi", "Red Cross"),
            ("University Blood Drive", "2026-11-02", "JNU Campus, Delhi", "Student Union"),
        ]
        for name, d, loc, org in camps:
            db.session.add(Camp(
                name=name,
                date=datetime.strptime(d, "%Y-%m-%d").date(),
                location=loc,
                organizer=org,
            ))

    # Sample users
    if User.query.filter_by(role="user").count() == 0:
        samples = [
            ("Rahul Sharma", "rahul@example.com", "O+", "+91 98765 11111", "Mumbai"),
            ("Priya Patel", "priya@example.com", "B+", "+91 98765 22222", "Ahmedabad"),
            ("Amit Kumar", "amit@example.com", "A+", "+91 98765 33333", "Delhi"),
        ]
        for name, email, blood, phone, city in samples:
            u = User(name=name, email=email, blood_group=blood, phone=phone, city=city, role="user")
            u.set_password("password123")
            db.session.add(u)

    # Sample donations
    if Donation.query.count() == 0:
        db.session.add(Donation(
            name="Rahul Sharma", email="rahul@example.com", phone="+91 98765 11111",
            blood="O+", age=28, city="Mumbai", preferred_date=date(2026, 10, 1),
            notes="", status="Pending", submitted_at=date(2026, 9, 20),
        ))
        db.session.add(Donation(
            name="Priya Patel", email="priya@example.com", phone="+91 98765 22222",
            blood="B+", age=32, city="Ahmedabad", preferred_date=date(2026, 10, 5),
            notes="First time donor", status="Pending", submitted_at=date(2026, 9, 22),
        ))

    # Sample activities
    if Activity.query.count() == 0:
        acts = [
            ("Donation", "O+ unit collected at City Central", "2026-09-24", "Completed"),
            ("Request", "A- blood requested by City Hospital", "2026-09-23", "Fulfilled"),
            ("Camp", "New camp scheduled at IIT Bombay", "2026-09-22", "Upcoming"),
            ("Registration", "New donor registered: Priya Patel", "2026-09-21", "Active"),
        ]
        for t, details, d, status in acts:
            db.session.add(Activity(
                type=t, details=details,
                date=datetime.strptime(d, "%Y-%m-%d").date(),
                status=status,
            ))

    db.session.commit()
    print("Database seeded successfully.")


# ───────────────────────── Entry point ─────────────────────────

if __name__ == "__main__":
    with app.app_context():
        try:
            seed_database()
            print("BloodVault backend ready.")
            print("Admin login → email: admin@bloodvault.com  password: admin@123")
        except Exception as e:
            print(f"WARNING: Could not seed database: {e}")
            print("Make sure MySQL is running and the database 'bloodvault2.0' exists.")
            print("Example:")
            print("  CREATE DATABASE `bloodvault2.0` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")

    app.run(host="0.0.0.0", port=5000, debug=True)