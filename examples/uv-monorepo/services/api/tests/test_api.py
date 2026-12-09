from api.main import status


def test_status():
    assert status() == {"queued": 0}
