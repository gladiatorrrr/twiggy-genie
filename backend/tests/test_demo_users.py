from sqlalchemy import func, select

from app.models import User
from scripts import demo_users
from scripts.demo_users import DEMOS, PASSWORD


def test_demo_accounts_are_created_once_and_reset_after(client, db, add):
    for _ in range(2):  # running it again changes nothing
        for demo in DEMOS:
            demo_users.reset(db, demo)
        db.commit()
    emails = [demo.email for demo in DEMOS]
    assert db.scalar(select(func.count()).select_from(User).where(User.email.in_(emails))) == 3

    login = client.post("/api/auth/login", json={"email": DEMOS[0].email, "password": PASSWORD})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.patch("/api/me", json={"city": "Delhi"}, headers=headers).status_code == 200
    me = client.get("/api/me", headers=headers).json()
    assert me["city"] == "Delhi"

    demo_users.reset(db, DEMOS[0])
    db.commit()
    me = client.get("/api/me", headers=headers).json()
    assert (me["city"], me["diet"], me["allergens"]) == ("Bengaluru", "veg", ["peanut"])
    assert me["is_guest"] is False and me["is_eval_user"] is False


def test_the_demo_profiles_match_the_readme():
    assert [(d.diet, d.city, [a.value for a in d.allergens]) for d in DEMOS] == [
        ("veg", "Bengaluru", ["peanut"]), ("jain", "Mumbai", []), ("nonveg", "Pune", ["egg"]),
    ]  # fmt: skip
