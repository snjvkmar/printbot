def test_skeleton_imports():
    import app
    import app.core
    import app.channels
    import app.generators
    import app.db

    assert app is not None
