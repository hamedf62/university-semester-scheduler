from enum import Enum


class Degree(str, Enum):
    ASSOCIATE = "associate"
    BACHELOR = "bachelor"
    MASTER = "master"
    PHD = "phd"


class SemesterType(int, Enum):
    FIRST = 1   # ترم مهر
    SECOND = 2  # ترم بهمن
    SUMMER = 3  # ترم تابستان


class WeekParity(str, Enum):
    BOTH = "both"
    ODD = "odd"
    EVEN = "even"


class RoomType(str, Enum):
    NORMAL = "normal"
    COMPUTER_SITE = "computer_site"
    LAB = "lab"
    WORKSHOP = "workshop"
    GALLERY = "gallery"


#: هفته‌هایی که یک جلسه در آن‌ها برگزار می‌شود: 0 = فرد، 1 = زوج
PARITY_WEEKS: dict[WeekParity, tuple[int, ...]] = {
    WeekParity.BOTH: (0, 1),
    WeekParity.ODD: (0,),
    WeekParity.EVEN: (1,),
}


def meetings_per_cycle(units: int) -> tuple[int, int]:
    """قاعدهٔ واحد → جلسه در چرخهٔ دو هفته.

    1 unit  -> 1 جلسه (فرد)          = 0.5 جلسه در هفته
    2 units -> 1 جلسه (هر دو هفته)    = 1
    3 units -> 2 (هر دو) + 1 (فرد)   = 1.5
    ...
    """
    units = max(1, int(units))
    return units // 2, units % 2
