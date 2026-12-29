from app.core.config.main import get_app_settings

from .base import BaseMapper, SplitMode
from .layer import LayerMapper
from .regex import RegexMapper
from .simple import SimpleMapper
from .well import TRANSLATE_TO, WellMapper
from .well_test_layer import WellTestLayerMapper

# Название месторождения
field_mapper = RegexMapper(split=False, delimiter=get_app_settings().delimiter)

# Название объекта
reservoir_mapper = RegexMapper(
    split=False, delimiter=get_app_settings().delimiter
)

# Список из нескольких объектов
multi_reservoir_mapper = RegexMapper(
    sort=True, unique=True, delimiter=get_app_settings().delimiter
)

# Список из нескольких объектов (другой способ разбивки)
multi_split_reservoir_mapper = RegexMapper(
    sort=True,
    unique=True,
    delimiter=get_app_settings().delimiter,
    split_mode=SplitMode.split_in,
)

# Номер скважины
well_mapper = WellMapper(split=False, delimiter=get_app_settings().delimiter)
well_no_branch_mapper = WellMapper(
    del_branch=True, split=False, delimiter=get_app_settings().delimiter
)
well_no_cache_mapper = WellMapper(
    split=False, cached=False, delimiter=get_app_settings().delimiter
)

# Список скважин
multi_well_mapper = WellMapper(
    unique=True, delimiter=get_app_settings().delimiter
)
multi_well_no_branch_mapper = WellMapper(
    unique=True, del_branch=True, delimiter=get_app_settings().delimiter
)

# Индекс пласта
layer_mapper = LayerMapper(split=False, delimiter=get_app_settings().delimiter)

# Список индексов пласта
multi_layer_mapper = LayerMapper(
    sort=True, delimiter=get_app_settings().delimiter
)
well_test_multi_layer_mapper = WellTestLayerMapper(
    unique=True,
    delimiter=get_app_settings().delimiter,
    split_mode=SplitMode.split_in,
)

# Название ГТМ
gtm_mapper = SimpleMapper(split=False, delimiter=get_app_settings().delimiter)
