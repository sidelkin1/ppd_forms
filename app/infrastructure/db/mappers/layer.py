from app.infrastructure.db.mappers.base import BaseMapper, WordOrder
from app.infrastructure.db.mappers.simple import ReplaceDict

LayerReplaceDict = dict[str, list[WordOrder]]


def flatten(iterable):
    for value in iterable:
        if isinstance(value, tuple):
            yield value
            continue
        try:
            yield from value
        except TypeError:
            yield value


class LayerMapper(BaseMapper):
    def __init__(
        self,
        *,
        replace: ReplaceDict | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.replace: LayerReplaceDict = {}
        self.update(replace)

    def prepare_replace(self, replace: ReplaceDict) -> LayerReplaceDict:
        return {
            key: self.split_words(value[self.WORD], value[self.ORDER])
            for key, value in replace.items()
        }

    def remake_replace(self, replace: LayerReplaceDict) -> None:
        for key, pairs in replace.items():
            replace[key] = list(
                flatten(
                    self.replace.get(pair[self.WORD], pair) for pair in pairs
                )
            )

    def replace_word(
        self, word: WordOrder, max_order: int
    ) -> tuple[WordOrder, int]:
        replaced = self.replace.get(word[self.WORD], [word])
        max_pair_order = max(pair[self.ORDER] for pair in replaced)
        return replaced, max(max_order, max_pair_order)  # type: ignore[return-value]

    def unique_words(self, result: list[WordOrder]) -> list[WordOrder]:
        return super().unique_words(flatten(result))

    def sort_words(
        self, result: list[WordOrder], max_order: int
    ) -> list[WordOrder]:
        return super().sort_words(flatten(result), max_order)

    def update(
        self,
        replace: ReplaceDict | None = None,
        *,
        full: bool = False,
    ) -> None:
        if replace:
            prepared = self.prepare_replace(replace)
            if full:
                self.replace = prepared
            else:
                self.replace.update(prepared)
            self.remake_replace(self.replace)
        self.invalidate()
