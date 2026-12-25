from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Money = Annotated[float, Field(gt=0, le=1000000, allow_inf_nan=False)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Profile(Schema):
    city: Text
    diet: Diet = "veg"
    allergens: list[Text] = Field(default_factory=list, max_length=40)
    budget: Money = 500
    address: str = Field(default="", max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Supply both coordinates.")
        return self


class Credentials(Schema):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Signup(Credentials):
    profile: Profile


class Limits(Schema):
    diet: Diet | None = None
    allergens: list[Text] = Field(default_factory=list, max_length=40)
    budget: Money | None = None
    max_eta: int | None = Field(None, ge=1, le=1440)


class Filters(Limits):
    query: str = Field("", max_length=150)
    restaurant_name: str = Field("", max_length=150)
    cuisine: str = Field("", max_length=80)
    city: str = Field("", max_length=100)
    veg: bool = False
    min_rating: float = Field(0, ge=0, le=5)
    max_price: Money | None = None
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)
    limit: int = Field(10, ge=1, le=100)
    dishes_per_restaurant: int | None = Field(None, ge=1, le=100)
    restaurant_id: str | None = None
    include_closed: bool = False


class Item(Schema):
    dish_id: Text
    quantity: int = Field(1, ge=0, le=50, strict=True)
    operation: Literal["add", "set", "remove", "swap"] = "add"
    replace_dish_id: Text | None = None
    constraints: Limits | None = None


class PreviewInput(Schema):
    acknowledgement_id: Text | None = None


class Confirm(Schema):
    confirmation_id: Text


class Turn(Schema):
    message: str = Field(min_length=1, max_length=1200)


class Food(Schema):
    dish_id: str
    restaurant_id: str
    name: str
    price: float
    diet: str
    jain_friendly: bool
    allergens: list[str] | None
    spice_level: int
    prep_time: int
    available: bool
    dish_rating: float | None = None
    eta: int
    rating: float


class Place(Schema):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    distance_km: float
    dishes: list[Food]


class Results(Schema):
    restaurants: list[Place]


class MenuDish(Food):
    blocked_reason: str | None = None


class MenuVenue(Place):
    dishes: list[MenuDish]


class Line(Food):
    quantity: int
    subtotal: float


class Cart(Schema):
    items: list[Line]
    restaurant_id: str | None
    restaurant: str | None
    total: float
    eta: int
    version: int
    budget: float
    address: str
    issue: str | None = None


class Preview(Cart):
    confirmation_id: str | None = None
    acknowledgement_id: str | None = None
    expires_at: float
    requires_extra_approval: bool


class Receipt(Schema):
    order_id: str
    cart: Cart
    status: str
    placed_at: float
    cancellable: bool
    seconds_left: int


class History(Schema):
    orders: list[Receipt]
