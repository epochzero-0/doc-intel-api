from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import create_engine, text

from app import main
from app.database import Base, engine
from tests.conftest import register_and_login, upload


def test_a_database_from_before_the_new_columns_is_upgraded_and_still_answers(client):
    headers = register_and_login(client, "a@example.com")
    doc_id = upload(client, headers)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE chunks DROP COLUMN page_start, DROP COLUMN page_end, DROP COLUMN section"))
        conn.execute(text("DROP TABLE requests"))

    main.startup_event()

    r = client.post("/documents/chat", headers=headers, json={"query": "launch code", "document_id": doc_id})
    assert "pineapple" in r.json()["answer"]
    with engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM requests")).scalar() == 1  # the question just asked


def test_a_worker_restarts_while_a_question_is_being_answered(monkeypatch):
    impatient = create_engine(engine.url, connect_args={"options": "-c lock_timeout=2s"})
    monkeypatch.setattr(main, "engine", impatient)
    with engine.connect() as question:
        question.execute(text("SELECT count(*) FROM chunks JOIN documents ON true"))  # its transaction stays open
        main.startup_event()  # fails after 2 s if it has to wait for the question
    impatient.dispose()


def test_workers_starting_together_on_an_empty_database_all_start():
    for _ in range(5):
        Base.metadata.drop_all(bind=engine)
        with ThreadPoolExecutor(4) as pool:
            for started in [pool.submit(main.startup_event) for _ in range(4)]:
                started.result()
