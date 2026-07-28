from app.database import SessionLocal, reset_db
from app.models import Customer, Agent

CUSTOMERS = [
    ("Priya Sharma", "priya.sharma@acmecorp.com", "enterprise"),
    ("Rohit Verma", "rohit.verma@nimbusretail.com", "pro"),
    ("Anjali Mehta", "anjali.mehta@brightfin.io", "standard"),
    ("David Chen", "david.chen@globex.com", "enterprise"),
    ("Fatima Khan", "fatima.khan@lumensoft.com", "pro"),
]

AGENTS = [
    ("Arjun Rao", "support"),
    ("Sara Kapoor", "senior"),
    ("Neha Joshi", "billing"),
]


def seed_environment():
    """Reset DB and load a deterministic baseline world state.
    Called before every episode so results are reproducible."""
    reset_db()
    db = SessionLocal()
    try:
        for name, email, tier in CUSTOMERS:
            db.add(Customer(name=name, email=email, plan_tier=tier))
        for name, role in AGENTS:
            db.add(Agent(name=name, role=role))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_environment()
    print("Environment seeded.")
