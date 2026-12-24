"""The server has 1 GB for the app and Postgres together."""
from app import main


def test_the_app_is_started_with_a_memory_limit():
    with open("infra/host/bootstrap.sh", encoding="utf-8") as f:
        run = next(line for line in f if line.startswith("docker run -d --name api "))
    assert "--memory 700m --memory-swap 1000m" in run


def test_memory_is_given_back_after_a_file(monkeypatch):
    given = []
    monkeypatch.setattr(main, "process_document_task", lambda *args: None)
    monkeypatch.setattr(main.limits, "finish_upload", lambda *args, **kwargs: None)
    monkeypatch.setattr(main, "give_back_memory", lambda: given.append(1))
    main.read_document(1, "1/x.pdf", 1)
    assert given == [1]


def test_giving_memory_back_does_nothing_harmful_where_it_is_not_supported():
    main.give_back_memory()
