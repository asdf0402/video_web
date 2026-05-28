class UserAlreadyExists(Exception):
    def __init__(self, field: str):
        self.field = field
        super().__init__(f"User with this {field} already exists")
