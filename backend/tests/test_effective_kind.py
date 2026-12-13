def test_precedence():
    from app.services.effective_kind import effective_room_kind as kind

    assert kind(None, None, 'lab') == 'lab'
    assert kind(None, 'gym', 'lab') == 'gym'
    assert kind('normal', 'gym', 'lab') == 'normal'
