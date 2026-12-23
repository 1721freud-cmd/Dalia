class AppState:
    def __init__(self):
        self.shutting_down = False
        self.lock_file = None
        self.lock_file_path = None

        self.mutex_handle = None


_app_state = AppState()


def get_app_state() -> AppState:
    return _app_state
