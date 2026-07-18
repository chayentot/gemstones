import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from supabase import Client, create_client

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-secret-before-production"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")


def require_supabase_config() -> None:
    if not all((SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY)):
        raise RuntimeError(
            "Missing Supabase settings. Copy .env.example to .env and add your project URL and keys."
        )


def public_supabase() -> Client:
    require_supabase_config()
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)


def admin_supabase() -> Client:
    require_supabase_config()
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def money_from_cents(cents) -> str:
    return f"₱{int(cents or 0) / 100:,.2f}"


@app.template_filter("money")
def money_filter(cents):
    return money_from_cents(cents)


@app.template_filter("datetime_local")
def datetime_local_filter(value):
    dt = parse_datetime(value)
    if not dt:
        return "—"
    return dt.astimezone().strftime("%b %d, %Y %I:%M %p")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    if not user_id:
        g.user = None
        return

    try:
        result = (
            admin_supabase()
            .table("profiles")
            .select("id,name,email,wallet_cents,points,created_at")
            .eq("id", user_id)
            .single()
            .execute()
        )
        g.user = result.data
        if not g.user:
            session.clear()
    except Exception:
        g.user = None
        session.clear()


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "danger")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
        else:
            try:
                response = public_supabase().auth.sign_up(
                    {
                        "email": email,
                        "password": password,
                        "options": {"data": {"name": name}},
                    }
                )
                if response.session and response.user:
                    session.clear()
                    session["user_id"] = str(response.user.id)
                    flash("Your account was created.", "success")
                    return redirect(url_for("home"))

                flash(
                    "Account created. Check your email to confirm the account, then log in.",
                    "success",
                )
                return redirect(url_for("login"))
            except Exception as error:
                message = str(error)
                if "already" in message.lower() or "registered" in message.lower():
                    message = "That email address is already registered."
                flash(message, "danger")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        try:
            response = public_supabase().auth.sign_in_with_password(
                {"email": email, "password": password}
            )
            if not response.user:
                raise ValueError("Invalid email or password.")
            session.clear()
            session["user_id"] = str(response.user.id)
            return redirect(url_for("home"))
        except Exception:
            flash("Invalid email, password, or unconfirmed account.", "danger")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def home():
    result = (
        admin_supabase()
        .table("memberships")
        .select("*,gemstones(name)")
        .eq("user_id", g.user["id"])
        .order("created_at", desc=True)
        .execute()
    )

    now = utc_now()
    membership_cards = []
    for item in result.data or []:
        row = dict(item)
        row["gemstone_name"] = (row.get("gemstones") or {}).get("name", "Gemstone")
        next_redeem = parse_datetime(row.get("next_redeem_at"))
        row["ready"] = bool(
            row.get("status") == "active" and next_redeem and now >= next_redeem
        )
        row["remaining_claims"] = max(
            0, int(row["max_claims"]) - int(row["claims_completed"])
        )
        membership_cards.append(row)

    return render_template("home.html", memberships=membership_cards, now=now)


@app.route("/membership")
@login_required
def membership():
    result = (
        admin_supabase()
        .table("gemstones")
        .select("*")
        .eq("active", True)
        .order("price_cents")
        .execute()
    )
    return render_template("membership.html", gemstones=result.data or [])


@app.route("/buy/<int:gemstone_id>", methods=["POST"])
@login_required
def buy(gemstone_id):
    try:
        result = admin_supabase().rpc(
            "purchase_membership",
            {"p_user_id": g.user["id"], "p_gemstone_id": gemstone_id},
        ).execute()
        stone_name = (result.data or {}).get("gemstone_name", "gemstone")
        flash(f"You purchased the {stone_name} membership.", "success")
    except Exception as error:
        flash(clean_database_error(error, "The purchase could not be completed."), "danger")
    return redirect(url_for("membership"))


@app.route("/redeem/<int:membership_id>", methods=["POST"])
@login_required
def redeem(membership_id):
    try:
        result = admin_supabase().rpc(
            "redeem_membership",
            {"p_user_id": g.user["id"], "p_membership_id": membership_id},
        ).execute()
        data = result.data or {}
        flash(
            f"You redeemed {data.get('points_awarded', 0)} points from {data.get('gemstone_name', 'your gemstone')}.",
            "success",
        )
    except Exception as error:
        flash(clean_database_error(error, "The redemption could not be completed."), "danger")
    return redirect(url_for("home"))


@app.route("/profile")
@login_required
def profile():
    db = admin_supabase()
    wallet_transactions = (
        db.table("wallet_transactions")
        .select("*")
        .eq("user_id", g.user["id"])
        .order("created_at", desc=True)
        .limit(20)
        .execute()
        .data
        or []
    )
    point_transactions = (
        db.table("point_transactions")
        .select("*")
        .eq("user_id", g.user["id"])
        .order("created_at", desc=True)
        .limit(20)
        .execute()
        .data
        or []
    )
    memberships = (
        db.table("memberships")
        .select("status")
        .eq("user_id", g.user["id"])
        .execute()
        .data
        or []
    )
    totals = {
        "memberships": len(memberships),
        "active_memberships": sum(1 for item in memberships if item["status"] == "active"),
    }
    return render_template(
        "profile.html",
        wallet_transactions=wallet_transactions,
        point_transactions=point_transactions,
        totals=totals,
    )


@app.route("/cash-in", methods=["POST"])
@login_required
def cash_in():
    amount_text = request.form.get("amount", "").strip()
    try:
        amount = Decimal(amount_text).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount < Decimal("50.00"):
            raise ValueError("Minimum demo cash-in is ₱50.00.")
        if amount > Decimal("1000000.00"):
            raise ValueError("Cash-in amount is too large.")
        cents = int(amount * 100)
        admin_supabase().rpc(
            "demo_cash_in", {"p_user_id": g.user["id"], "p_amount_cents": cents}
        ).execute()
        flash(f"Demo cash-in of {money_from_cents(cents)} was added to your wallet.", "success")
    except (InvalidOperation, ValueError) as error:
        flash(str(error) or "Enter a valid amount.", "danger")
    except Exception as error:
        flash(clean_database_error(error, "Cash-in could not be completed."), "danger")
    return redirect(url_for("profile"))


def clean_database_error(error: Exception, fallback: str) -> str:
    text = str(error)
    known_messages = [
        "Membership not found.",
        "This membership is already complete.",
        "This gemstone is not ready to redeem yet.",
        "This gemstone is not available.",
        "Your wallet balance is not enough. Please cash in first.",
        "Minimum demo cash-in is ₱50.00.",
        "Cash-in amount is too large.",
    ]
    for message in known_messages:
        if message.lower() in text.lower():
            return message
    return fallback


@app.context_processor
def inject_globals():
    return {"utc_now": utc_now}


if __name__ == "__main__":
    require_supabase_config()
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
