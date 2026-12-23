import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import promote_admin as cli
from app.core.database import Base
from app.core.security import verify_password
from app.models import User, AdminLog


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(id=4, username="Tester", email="Tester@example.com", hashed_password="unchanged"))
        session.commit()
        yield session
    engine.dispose()


def inputs(monkeypatch, *values):
    answers = iter(values)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(cli, "getpass", lambda _: next(answers))


@pytest.mark.parametrize("key", ["tester", "tester@example.COM", 4])
def test_promote(db, monkeypatch, key):
    inputs(monkeypatch, *([key] if key != 4 else []), "4")
    cli.promote(db, 4 if key == 4 else None)
    u = db.get(User, 4)
    assert u.is_admin and u.token_version == 1 and u.hashed_password == "unchanged"
    assert db.scalar(select(AdminLog)).actor_id == u.id


def test_blocked_or_missing(db, monkeypatch):
    inputs(monkeypatch, "absent")
    with pytest.raises(SystemExit, match="в этой базе нет"):
        cli.promote(db, None)
    db.get(User, 4).is_active = False
    db.commit()
    with pytest.raises(SystemExit, match="заблокирован"):
        cli.promote(db, 4)
    assert not db.get(User, 4).is_admin


def test_create_admin(db, monkeypatch):
    password = "Local-only-test-123"
    inputs(monkeypatch, "newAdmin", "pm@example.com", password, password)
    cli.create(db)
    user = db.scalar(select(User).where(User.username == "newAdmin"))
    assert user.is_active and user.is_admin and verify_password(password, user.hashed_password)
    inputs(monkeypatch, "another", "PM@example.com")
    with pytest.raises(SystemExit, match="уже используется"):
        cli.create(db)
