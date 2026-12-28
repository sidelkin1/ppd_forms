from typing import Annotated

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

field_type = Annotated[str, mapped_column(String(50))]
well_type = Annotated[str, mapped_column(String(10))]
multi_well_type = Annotated[str, mapped_column(String(100))]
reservoir_type = Annotated[str, mapped_column(String(100))]
multi_reservoir_type = Annotated[str, mapped_column(String(200))]
layer_type = Annotated[str, mapped_column(String(20))]
multi_layer_type = Annotated[str, mapped_column(String(100))]
gtm_type = Annotated[str, mapped_column(String(20))]
