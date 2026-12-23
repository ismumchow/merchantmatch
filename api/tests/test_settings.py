from core.db_url import build


def test_build_database_url_quotes_password():
    url = build(
        host="db.internal", port="5432", name="merchantmatch", user="app", password="p@ss/w:rd"
    )
    assert url == "postgres://app:p%40ss%2Fw%3Ard@db.internal:5432/merchantmatch"


def test_build_database_url_defaults_port():
    assert build(host="h", port=None, name="d", user="u", password="p") == "postgres://u:p@h:5432/d"
