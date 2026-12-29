from sqlalchemy import types


class BaseType(types.TypeDecorator):
    __abstract__ = True

    impl = types.String

    cache_ok = True

    # Метод нужен, чтобы `cache_ok` появлялся в `__dict__` подклассов.
    def __init_subclass__(cls, /, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.cache_ok = BaseType.cache_ok

    @property
    def python_type(self):
        return str
