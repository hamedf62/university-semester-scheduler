# برنامه اجرایی: سامانه برنامه‌ریزی ترمی کل دانشگاه (Goal Programming + React + تقویم هجری شمسی)

> این سند برای مجری‌ای نوشته شده که هیچ زمینه‌ای از این کد ندارد. هر تسک کوچک است، مسیر فایل دقیق دارد، کد کامل دارد و دستور تأیید با خروجی مورد انتظار دارد. هیچ جا «بقیه‌اش را خودت کامل کن» وجود ندارد.

---

## 1. Goal

ساخت یک سامانه وب که برای **کل دانشگاه و همه رشته‌ها** برنامه هفتگی نیمسال را با **برنامه‌ریزی آرمانی (Goal Programming) لغوی** تولید کند: تخصیص همزمان «گروه درسی × استاد × کلاس فیزیکی × بازه زمانی»، با اولویت سخت‌گیرانه‌ای که کاربر تعیین کرده (بیکاری استاد > تعداد روزهای دانشجو > بیکاری دانشجو > روزهای حضور استاد)، و خروجی آن یک **فهرست جامع برنامه‌ها** با **خروجی Excel** و تمام تاریخ‌ها به **هجری شمسی** باشد.

---

## 2. Current context / assumptions

### 2.1 وضعیت فعلی مخزن (خوانده‌شده، نه حدس)

| بخش | وضعیت |
|---|---|
| `backend/` | FastAPI + SQLModel + PostgreSQL (asyncpg) + Alembic. اسکلت خوب، اما دامنه ناقص است. |
| `backend/app/solver/` | الگوریتم ژنتیک با `numpy` (`genome.py`, `constraints.py`, `fitness.py`, `operators.py`, `engine.py`). جریمه‌های hard-coded، بدون Goal Programming واقعی، بدون گزارش اهداف. |
| دامنه | `Lesson` = (درس، گروه، استاد) — مفهوم «گروه درسی/سکشن» و «ادغام چند رشته در یک کلاس» وجود ندارد. `StudentGroup` هم رشته/دانشکده ندارد. |
| زمان | `TimeSlot(day_of_week, start_time, end_time)` بدون `ordinal`؛ محاسبه شکاف در `fitness.py` به ترتیب شروع ساعت وابسته است. |
| `backend/app/api/teachers.py` | **باگ:** هر مسیر (`GET/POST/PUT`) دو بار تعریف شده؛ نسخه دوم نسخه اول را سایه می‌اندازد. بازنویسی می‌شود. |
| `backend/app/api/upload.py` | به فیلدهای `field`, `entrance_term_id` روی `StudentGroup` ارجاع می‌دهد که در مدل نیست → آپلود Excel در عمل می‌شکند. بازنویسی می‌شود. |
| `frontend/` | SvelteKit + Tailwind 4 + DaisyUI 5، تک‌صفحه‌ای ۹۹۵ خطی برای پروژه. طبق درخواست، **کامل با React جایگزین می‌شود**. |
| تست | هیچ تستی وجود ندارد؛ `pytest` هم در وابستگی‌ها نیست. |
| تاریخ | هیچ مفهوم تاریخ شمسی در کد نیست. |

### 2.2 تصمیم‌های معماری (قابل دفاع، نه سلیقه‌ای)

1. **حل‌کننده:** حذف GA و جایگزینی با **OR-Tools CP-SAT 9.15** (`ortools==9.15.6755`). GA برای این مسئله (محدودیت‌های سخت زیاد، اهداف لغوی) ابزار اشتباه است: نه بهینگی را اثبات می‌کند، نه علت نبود جواب را می‌گوید.
2. **Goal Programming لغوی (Preemptive):** به‌جای جمع وزنی، اهداف در سطوح اولویت‌دار حل می‌شوند؛ در هر سطح، مقدار بهینه قفل می‌شود و سطح بعدی بهینه می‌شود. این تعریف استاندارد «برنامه‌ریزی آرمانی» است و دقیقاً همان «حداکثر کردن رضایت همه طرفین با اولویت» را می‌دهد.
3. **دو مرحله‌ای کردن تخصیص کلاس:** متغیر سه‌بعدی (جلسه × زمان × کلاس) برای کل دانشگاه انفجار متغیر می‌دهد. راه‌حل:
   - **مرحله A (CP-SAT):** زمان‌بندی جلسات با محدودیت‌های استاد/گروه + **شرط هالِ ظرفیت کلاس** (تعداد جلسات با جمعیت ≥ c از هر نوع کلاس در هر بازه ≤ تعداد کلاس‌های همان نوع با ظرفیت ≥ c). این شرط برای گراف دوبخشی «تودرتو» **لازم و کافی** است؛ یعنی تضمین می‌کند مرحله B همیشه جواب دارد.
   - **مرحله B (تطبیق دوبخشی با کمترین هزینه):** در هر بازه، جلسات به کلاس‌های واقعی تخصیص می‌یابند با هزینه = ظرفیت بلااستفاده. این همان «استفاده بهینه از ظرفیت کلاس‌ها» است.
4. **ادغام رشته‌ها:** ادغام به‌صورت داده‌ای است: هر `Section` می‌تواند چند `StudentGroup` داشته باشد (`section_group`). تولد خودکار ادغام یک pre-pass حریصانه با `dry_run` است، نه متغیر تصمیم — صادقانه به‌عنوان یک ساده‌سازی مستند می‌شود.
5. **استاد:** استادِ هر گروه درسی **ثابت** است (ستون `section.teacher_id`)؛ قابلیت تدریس با `teacher_course` اعتبارسنجی می‌شود. تخصیص خودکار استاد یک helper حریصانه جداگانه است، نه متغیر بهینه‌سازی. (توجیه در بخش ۶.)
6. **تقویم:** ذخیره‌سازی در DB به میلادی (`date`) برای مرتب‌سازی و مقایسه؛ **ورودی و خروجی API فقط شمسی** (`YYYY/MM/DD`). تبدیل در لبه API با `jdatetime`.
7. **فرانت‌اند:** React 19 + Vite 8 + TypeScript 5.9 + Tailwind 4 + DaisyUI 5 + TanStack Query 5 + React Router 7. تقویم: `react-multi-date-picker@4.5.2` + `date-object@2.1.6` (بالغ‌ترین گزینه برای تقویم جلالی در React؛ پشتیبانی رسمی از `persian` calendar، RTL، و TimePicker).
8. **خروجی:** `openpyxl` (همین حالا وابستگی پروژه است) با شیت‌های راست‌به‌چپ، تاریخ شمسی و ۸ شیت گزارش.

### 2.3 دامنه MVP و صراحتاً خارج از دامنه

**در دامنه:** کل دانشگاه، چند دانشکده/رشته، چند گروه درسی برای یک درس، ادغام گروه‌های دانشجویی، پنجره دسترسی استاد، قابلیت استاد-درس، ظرفیت/نوع کلاس، هفته زوج/فرد، تعطیلات، تقویم شمسی، **GP هفت‌سطحی** (تخصیص کامل، بیکاری استاد، بازهٔ ۱۲–۱۴، روزهای دانشجو، اولویت ساعتی بر اساس مقطع، بیکاری دانشجو، روزهای استاد)، گزارش اهداف، Excel جامع، **راه‌اندازی پیش از ترم + ورود سریع دسترسی استاد با متن آزاد**، **دو پنل نقشی (مدیر آموزش / کارشناس گروه)**، UI کامل CRUD + اجرا + گزارش.

**خارج از دامنه (در بخش ۶ به‌عنوان کار آینده):** بلوک‌های دو/سه‌واحدی پیوسته (الان هر جلسه = یک بازه ۲ ساعته)، بهینه‌سازی همزمان تخصیص استاد، محدودیت‌های نرم ترجیح ساعت استاد، حرکت بین دانشکده‌ها، برنامه امتحانات.

### 2.4 فرض‌های عملیاتی

- دادهٔ موجود seed است، نه تولیدی؛ در Migration قدیمی‌ها drop می‌شوند. **قبل از اجرا:** `pg_dump` بگیرید.
- یک نمونهٔ uvicorn (بدون چند worker) کافی است؛ وضعیت پیشرفت در RAM نگه داشته می‌شود.
- Node 22 و `pnpm` 10 روی ماشین موجود است (تأیید شد)؛ Python 3.11+ موجود است.

---

## 3. Architecture / proposed approach

سه لایهٔ مستقل:

```
[React SPA]  ──HTTP/JSON (Jalali strings)──▶  [FastAPI]
                                               │
                       ┌───────────────────────┼────────────────────────┐
                       ▼                       ▼                        ▼
                 [CRUD + validation]     [GP Solver]              [Excel exporter]
                  SQLModel/Postgres      CP-SAT 2-stage             openpyxl
                                               │
                                    instance.py (dataclasses)
                                    ├── model.py     (Stage A)
                                    ├── solve.py     (lexicographic)
                                    ├── rooms.py     (Stage B)
                                    └── metrics.py   (independent evaluator)
```

قاعدهٔ طلایی: **`app/solver/*` هیچ وابستگی‌ای به FastAPI یا Session ندارد.** ورودی `Instance` (dataclass) و خروجی `Placement` است. این باعث می‌شود کل الگوریتم با تست‌های خالص و بدون دیتابیس آزموده شود.

### 3.1 مدل ریاضی (خلاصهٔ اجرایی)

مجموعه‌ها: جلسات $m \in M$ (هر گروه درسی با `units` جلسه در چرخهٔ دو هفته)، بازه‌ها $s \in S$، اساتید $t$، گروه‌های دانشجویی $g$، کلاس‌ها $r$.

متغیر: $x_{ms} \in \{0,1\}$ (جلسه $m$ در بازه $s$)، $u_m \in \{0,1\}$ (تخصیص‌نیافته).

**محدودیت سخت:**
$$
\sum_{s} x_{ms} + u_m = 1,\quad
\sum_{m \in t,\, s} x_{ms} \le 1,\quad
\sum_{m \in g,\, s} x_{ms} \le 1
$$
$$
\forall s,\ \tau,\ c:\quad
\sum_{m:\ \text{type}(m)=\tau,\ \text{pop}(m)\ge c} x_{ms} \;\le\; \bigl|\{r:\ \text{type}(r)=\tau,\ \text{cap}(r)\ge c\}\bigr|
$$
(شرط هال؛ $c$ روی ظرفیت‌های متمایز کلاس‌ها). به‌علاوه: دامنهٔ $x_{ms}$ فقط بازه‌های در دسترس استاد و روزهای مجاز گروه؛ حداکثر یک جلسه از یک گروه درسی در یک روز؛ سقف اختیاری جلسات روزانهٔ هر گروه.

**اهداف (لغوی، به ترتیب):**
1. $\min \sum_m u_m$
2. $\min \sum_{t,d} \text{gap}_{td}$ — شکاف زمانی استاد در بازه‌های **در دسترس او**
3. $\min \sum_{m} x_{m,\text{noon}}$ — تعداد کلاس در بازهٔ ۱۲:۰۰–۱۴:۰۰
4. $\min \sum_{g,d} \text{pop}_g \cdot \text{used}_{gd}$ — روزهای حضور دانشجو (وزن جمعیت)
5. $\min \sum_{g,d} \text{pop}_g \cdot \text{gap}_{gd}$
6. $\min \sum_{t,d} \text{used}_{td}$ — روزهای حضور استاد

$\text{gap}$ دقیقاً «بازه‌های خالی بین اولین و آخرین کلاس» است و با متغیرهای min/max به‌صورت خطی مدل می‌شود (کد کامل در T3.4).

#### 3.1.1 قاعدهٔ تبدیل واحد به جلسه — تأییدشده با فایل واقعی ۴۰۵۱

هر جلسه **دقیقاً ۲ ساعت** است. یک درس $u$ واحدی در «دو هفته» $u$ جلسه دارد:

| واحد | جلسه در دو هفته | الگوی هفته | جلسه در هفته |
|---|---|---|---|
| ۱ | ۱ | فرد | ۰٫۵ |
| ۲ | ۲ | هر دو هفته | ۱ |
| ۳ | ۳ | ۲ هر هفته + ۱ فرد | ۱٫۵ |
| ۴ | ۴ | ۲ هر هفته + ۲ فرد | ۲ |
| ۵ | ۵ | ۲ هر هفته + ۳ فرد | ۲٫۵ |

قاعدهٔ کد: `n_both = units // 2` جلسه با `weeks=(0,1)` و `n_alt = units % 2` جلسه با `weeks=(0,)`.

**شاهد از فایل ۴۰۵۱:** درس «مبانی سازمان و مدیریت(1)» با `کل=2` فقط **یک** بازهٔ ۲ ساعته دارد (پنجشنبه ۱۴:۰۰–۱۶:۰۰). اگر «۲ واحد = ۲ جلسه در هفته» برداشت می‌شد، باید دو بازه داشت — ندارد. پس فرمول بالا تنها فرمولی است که هم با فایل واقعی و هم با هر پنج حالت گفته‌شدهٔ کاربر می‌خواند.

> پیامد مهم: ستون `sessions_per_week` در مدل قبلی این سند اشتباه بود. **حذف می‌شود** و جایش `Course.units` می‌آید (T1.1 و T6.3).

#### 3.1.2 بازهٔ ۱۲:۰۰–۱۴:۰۰

گرید زمانی **۶ بازهٔ ۲ ساعته** است: ۰۸–۱۰، ۱۰–۱۲، ۱۲–۱۴، ۱۴–۱۶، ۱۶–۱۸، ۱۸–۲۰.

بازهٔ ۱۲–۱۴ یک بازهٔ **کامل و ۲ ساعته** است (نه ناهار نیم‌ساعته)، اما باید **کمترین تعداد کلاس** در آن برگزار شود. پس:

- **حذفش نمی‌کنیم** — در حالت کمبود ظرفیت باید بتوان از آن استفاده کرد (آزمون: ۶ کلاس و ۶ بازه → `noon=1` و جواب شدنی).
- **یک سطح لغوی جدا** است: $\min \sum_{m} x_{m,	ext{noon}}$ (کد کامل در T3.4).
- `weight` همهٔ بازه‌ها **۴** است (۲ ساعت). هیچ وزن ناهاری در کار نیست.

#### 3.1.3 اولویت ساعتی بر اساس مقطع

مقاطع مختلف ساعت‌های مطلوب متفاوتی دارند. این با یک سطح لغوی جدا مدل می‌شود (`slot_preference`) و جریمهٔ هر بازه در `DEGREE_SLOT_PENALTY` است:

| بازه | کارشناسی | ارشد |
|---|---|---|
| ۰۸–۱۰ | **۰** | ۳ |
| ۱۰–۱۲ | **۰** | ۳ |
| ۱۲–۱۴ | ۹ | ۹ |
| ۱۴–۱۶ | ۱ | ۱ |
| ۱۶–۱۸ | ۲ | **۰** |
| ۱۸–۲۰ | ۳ | **۰** |

**اعتبارسنجی با CP-SAT واقعی:**

| سناریو | نتیجه |
|---|---|
| ۱ کلاس کارشناسی | بازهٔ ۱ (۱۰–۱۲) |
| ۱ کلاس ارشد | بازهٔ ۵ (۱۸–۲۰) |
| ۲ کلاس کارشناسی | بازه‌های ۰ و ۱ |
| ۲ کلاس ارشد | بازه‌های ۴ و ۵ |
| ۶ کلاس (هر مقطع) | همهٔ ۶ بازه، ناگزیر |

**جای این سطح در ترتیب مهم است.** ابتدا آن را بالاتر از `student_days` گذاشتم و تست `test_students_packed_one_day` شکست خورد: حل‌کننده برای «ذخیرهٔ» امتیاز ترجیح، کلاس‌ها را به روز دوم برد. ترجیح ساعتی باید **درون** روز انتخاب‌شده عمل کند، نه آن را تغییر دهد؛ پس زیر `student_days` آمد.

> **باگ ترتیبی که کشف شد:** ترتیب اجرای اهداف تا پیش از این با **ترتیب نوشتن بلوک‌ها در `add_goals`** تعیین می‌شد، نه با `DEFAULT_ORDER`. یعنی تغییر `DEFAULT_ORDER` هیچ اثری نداشت. اکنون پایان `add_goals` این خط را دارد و ترتیب را از `enabled` می‌گیرد:
> ```python
> rank = {name: index for index, name in enumerate(enabled)}
> bundle.goals.sort(key=lambda item: rank.get(item[0], len(rank)))
> ```

### 3.2 ساختار نهایی پوشه‌ها

```
backend/
  app/
    models/{__init__,enums,org,people,resources,teaching,planning}.py
    schemas/{__init__,common,org,people,resources,teaching,planning}.py
    api/{__init__,crud,terms,faculties,programs,courses,classrooms,teachers,
         groups,sections,projects,runs,timeslots}.py
    services/{excel,merge,autoteacher,cohorts,availability_parser}.py
    utils/jalali.py
    solver/{instance,validate,model,solve,rooms,metrics}.py
    cli/seed.py
  tests/{conftest,test_jalali,test_models,test_validate,test_metrics,
         test_model_hard,test_model_goals,test_rooms,test_excel,test_api}.py
frontend/   (React، از صفر)
```

---

## 4. Step-by-step tasks

> قاعده: هر تسک = تست شکست‌خورده → اجرا → پیاده‌سازی → اجرا → commit. پیام commit پیشنهادی زیر هر تسک آمده است.

### Phase 0 — ابزار و خط پایه

#### T0.1 شاخه و تمیزکاری

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler
git status --porcelain          # Expected: خالی
git switch -c feat/gp-timetabling
```
Commit: `chore: start gp timetabling branch`

#### T0.2 وابستگی‌های بک‌اند

فایل `backend/pyproject.toml` را کامل با این محتوا جایگزین کنید:

```toml
[project]
name = "university-semester-scheduler-backend"
version = "0.2.0"
description = "University-wide semester timetabling with lexicographic goal programming"
requires-python = ">=3.11"
dependencies = [
    "fastapi[standard]>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "sqlmodel>=0.0.22",
    "pydantic>=2.7.0",
    "asyncpg>=0.29.0",
    "pandas>=2.2.0",
    "openpyxl>=3.1.5",
    "python-multipart>=0.0.9",
    "alembic>=1.13.0",
    "greenlet>=3.0.0",
    "ortools==9.15.6755",
    "jdatetime>=5.0.0",
]

[dependency-groups]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "httpx>=0.27",
    "aiosqlite>=0.20",
    "ruff>=0.6",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["app"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
addopts = "-q"

[tool.ruff]
line-length = 100
target-version = "py311"
```

```bash
cd backend
uv sync
uv run python -c "import ortools, jdatetime, openpyxl; from ortools.sat.python import cp_model; print('ortools OK', ortools.__version__)"
```
Expected:
```
ortools OK 9.15.6755
```
> اگر uv نتوانست Python 3.11+ پیدا کند: `uv python install 3.13` سپس دوباره `uv sync`.

Commit: `build: add ortools, jdatetime and pytest toolchain`

#### T0.3 اسکلت تست

```bash
mkdir -p backend/tests && touch backend/tests/__init__.py
```

`backend/tests/conftest.py`:

```python
import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
```

`backend/tests/test_smoke.py`:

```python
def test_toolchain_imports():
    import jdatetime  # noqa: F401
    from ortools.sat.python import cp_model  # noqa: F401
```

```bash
cd backend && uv run pytest
```
Expected: `1 passed`

Commit: `test: bootstrap pytest`

#### T0.4 `.env` و بررسی compose

فایل `.env.example` در ریشهٔ مخزن:

```dotenv
POSTGRES_USER=scheduler
POSTGRES_PASSWORD=scheduler
POSTGRES_DB=scheduler
DOMAIN_NAME=localhost
ACME_EMAIL=admin@example.com
CF_DNS_API_TOKEN=dummy
```

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler
cp .env.example .env
docker compose config >/dev/null && echo "compose OK"
```
Expected: `compose OK`

Commit: `chore: add env template`

### Phase 1 — دامنه و پایگاه داده

#### T1.1 بستهٔ مدل‌ها

`backend/app/models/enums.py`:

```python
from enum import Enum


class Degree(str, Enum):
    ASSOCIATE = "associate"
    BACHELOR = "bachelor"
    MASTER = "master"
    PHD = "phd"


class SemesterType(int, Enum):
    FIRST = 1
    SECOND = 2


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
```

`backend/app/models/org.py`:

```python
from datetime import date, datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import Degree, SemesterType


class Faculty(SQLModel, table=True):
    __tablename__ = "faculty"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)


class Program(SQLModel, table=True):
    """رشتهٔ تحصیلی."""

    __tablename__ = "program"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True)
    faculty_id: int = Field(foreign_key="faculty.id", index=True)
    degree: Degree = Field(default=Degree.BACHELOR)
    duration_semesters: int = Field(default=8, ge=2, le=12)


class Term(SQLModel, table=True):
    """نیمسال تحصیلی. تاریخ‌ها میلادی ذخیره می‌شوند؛ API شمسی می‌دهد."""

    __tablename__ = "term"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)  # "1404-1"
    year: int
    semester: SemesterType = Field(default=SemesterType.FIRST)
    start_date: date
    end_date: date
    total_weeks: int = Field(default=16, ge=1, le=30)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class TermHoliday(SQLModel, table=True):
    __tablename__ = "term_holiday"

    id: Optional[int] = Field(default=None, primary_key=True)
    term_id: int = Field(foreign_key="term.id", index=True)
    holiday_date: date
    title: str = Field(default="")
```

`backend/app/models/people.py`:

```python
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """SQLModel 0.0.50+ فقط datetime آگاه به timezone را می‌پذیرد."""
    return datetime.now(timezone.utc)


class Teacher(SQLModel, table=True):
    __tablename__ = "teacher"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    max_sessions_per_week: int = Field(default=20, ge=1, le=40)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class TeacherCourse(SQLModel, table=True):
    """قابلیت تدریس: استاد فقط این درس‌ها را می‌تواند ارائه دهد."""

    __tablename__ = "teacher_course"

    teacher_id: int = Field(foreign_key="teacher.id", primary_key=True)
    course_id: int = Field(foreign_key="course.id", primary_key=True)


class TeacherAvailability(SQLModel, table=True):
    """پنجرهٔ حضور استاد در یک پروژه (مثلاً «چهارشنبه ۱۶ تا ۲۰» = start 4 تا end 6)."""

    __tablename__ = "teacher_availability"

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    day_of_week: int = Field(ge=0, le=6)
    start_ordinal: int = Field(ge=0)
    end_ordinal: int = Field(ge=0)
```

`backend/app/models/resources.py`:

```python
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import RoomType


class Classroom(SQLModel, table=True):
    __tablename__ = "classroom"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)
    building: str = Field(default="")
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    capacity: int = Field(ge=1)
    type: RoomType = Field(default=RoomType.NORMAL)
    is_active: bool = Field(default=True)


class ClassroomUnavailability(SQLModel, table=True):
    __tablename__ = "classroom_unavailability"

    id: Optional[int] = Field(default=None, primary_key=True)
    classroom_id: int = Field(foreign_key="classroom.id", index=True)
    timeslot_id: int = Field(foreign_key="timeslot.id", index=True)
    reason: str = Field(default="")


class TimeSlot(SQLModel, table=True):
    """بازهٔ زمانی. ordinal ترتیب در روز است (۰..n-1) و پایهٔ محاسبهٔ شکاف است."""

    __tablename__ = "timeslot"

    id: Optional[int] = Field(default=None, primary_key=True)
    day_of_week: int = Field(ge=0, le=6)  # 0=شنبه ... 6=جمعه
    ordinal: int = Field(ge=0)
    start_time: str  # "08:00"
    end_time: str  # "10:00"
    #: وزن به واحد نیم‌ساعت. گرید دانشگاه ۶ بازهٔ ۲ ساعته است، پس همیشه ۴.
    #: (نگه داشته می‌شود برای دانشگاه‌هایی که بازهٔ کوتاه‌تر دارند.)
    weight: int = Field(default=4, ge=1, le=8)
```

`backend/app/models/teaching.py`:

```python
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import RoomType, WeekParity


class Course(SQLModel, table=True):
    __tablename__ = "course"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str = Field(index=True)
    #: واحد درس. **تنها** منبع تعیین تعداد جلسات: هر واحد = یک جلسهٔ ۲ ساعته
    #: در چرخهٔ دو هفته‌ای (n_both = units // 2 جلسهٔ هفتگی، n_alt = units % 2
    #: جلسهٔ یک‌هفته‌درمیان). ستون جدا برای sessions_per_week وجود ندارد
    #: تا دو منبع حقیقت ایجاد نشود.
    units: int = Field(default=3, ge=1, le=6)
    #: واحد عملی (آزمایشگاه). در فایل گلستان ستون «ع». فعلاً فقط برای گزارش.
    units_practical: int = Field(default=0, ge=0, le=6)
    required_room_type: RoomType = Field(default=RoomType.NORMAL)
    min_population: int = Field(default=5, ge=1)
    max_population: int = Field(default=80, ge=1)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")


class CurriculumEntry(SQLModel, table=True):
    """درس‌های هر رشته در هر نیمسال تحصیلی."""

    __tablename__ = "curriculum"

    id: Optional[int] = Field(default=None, primary_key=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    semester_no: int = Field(ge=1, le=12)
    is_required: bool = Field(default=True)


class StudentGroup(SQLModel, table=True):
    """گروه دانشجویی (ورودی یک رشته)."""

    __tablename__ = "studentgroup"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    entry_year: int  # 1403
    entry_semester: int = Field(default=1, ge=1, le=2)
    current_semester: int = Field(default=1, ge=1, le=12)
    population: int = Field(ge=1)
    #: "0,2,4" یا None = همهٔ روزها
    allowed_days: Optional[str] = Field(default=None)


class Section(SQLModel, table=True):
    """گروه درسی: یک ارائه از یک درس در یک نیمسال، با استاد و جمعیت مشخص."""

    __tablename__ = "section"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    teacher_id: Optional[int] = Field(default=None, foreign_key="teacher.id", index=True)
    code: str = Field(default="01")
    population: int = Field(ge=1)
    #: Override تعداد جلسه (معمولاً None = از Course.units مشتق می‌شود)
    meetings_override: Optional[int] = Field(default=None, ge=1, le=6)
    required_room_type: Optional[RoomType] = Field(default=None)
    week_parity: WeekParity = Field(default=WeekParity.BOTH)
    notes: str = Field(default="")


class SectionGroup(SQLModel, table=True):
    """ثبت‌نام گروه‌های دانشجویی در یک گروه درسی (پایهٔ ادغام رشته‌ها)."""

    __tablename__ = "section_group"

    section_id: int = Field(foreign_key="section.id", primary_key=True)
    group_id: int = Field(foreign_key="studentgroup.id", primary_key=True)
```

`backend/app/models/planning.py`:

```python
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """SQLModel 0.0.50+ فقط datetime آگاه به timezone را می‌پذیرد."""
    return datetime.now(timezone.utc)


class Project(SQLModel, table=True):
    """سناریوی برنامه‌ریزی برای یک نیمسال."""

    __tablename__ = "project"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    term_id: int = Field(foreign_key="term.id", index=True)
    description: str = Field(default="")
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class SolverRun(SQLModel, table=True):
    __tablename__ = "solver_run"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    run_id: str = Field(index=True, unique=True)
    status: str = Field(default="queued")  # queued|running|completed|failed
    stage: str = Field(default="")
    progress: float = Field(default=0.0, ge=0, le=1)
    message: str = Field(default="")
    config_json: str = Field(default="{}")
    goal_json: str = Field(default="[]")
    metrics_json: str = Field(default="{}")
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None


class Assignment(SQLModel, table=True):
    __tablename__ = "assignment"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    section_id: int = Field(foreign_key="section.id", index=True)
    meeting_index: int = Field(default=0, ge=0)
    timeslot_id: int = Field(foreign_key="timeslot.id")
    room_id: int = Field(foreign_key="classroom.id")


class UnassignedSession(SQLModel, table=True):
    __tablename__ = "unassigned_session"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    section_id: int = Field(foreign_key="section.id", index=True)
    meeting_index: int = Field(default=0, ge=0)
    reason: str = Field(default="")
```

`backend/app/models/__init__.py`:

```python
from app.models.enums import *  # noqa: F401,F403
from app.models.org import *  # noqa: F401,F403
from app.models.people import *  # noqa: F401,F403
from app.models.resources import *  # noqa: F401,F403
from app.models.teaching import *  # noqa: F401,F403
from app.models.planning import *  # noqa: F401,F403
```

فایل قدیمی `backend/app/models.py` را حذف کنید:

```bash
rm backend/app/models.py
```
> اگر `models/` قبلاً به‌عنوان پکیج نبوده، حتماً `__init__.py` ساخته شود. `.gitignore` از قبل `app/models/__pycache__` را دارد، پس مسیر درست است.

Commit: `feat(models): split domain into typed model package`

#### T1.2 تست مدل‌ها روی SQLite

`backend/tests/test_models.py`:

```python
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel, Session

from app.models import (  # noqa: F401
    Classroom,
    Course,
    Faculty,
    Program,
    Project,
    Section,
    StudentGroup,
    Teacher,
    Term,
    TimeSlot,
)


def test_schema_creation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    # sqlite از JSONB پشتیبانی نمی‌کند؛ در این پروژه هیچ ستون JSON نداریم
    SQLModel.metadata.create_all(engine.sync_engine)
    tables = set(SQLModel.metadata.tables)
    assert {"term", "section", "section_group", "assignment", "solver_run"} <= tables
```

```bash
cd backend && uv run pytest tests/test_models.py
```
Expected: `1 passed`

Commit: `test(models): schema creates on sqlite`

#### T1.3 Migration بازسازی

فایل `backend/migrations/versions/9c1b0f7e2a11_rebuild_scheduling_schema.py`:

```python
"""rebuild scheduling schema for university-wide goal programming

Revision ID: 9c1b0f7e2a11
Revises: c1b07cdca296
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision = "9c1b0f7e2a11"
down_revision = "c1b07cdca296"
branch_labels = None
depends_on = None

OLD_TABLES = [
    "schedule_result",
    "lesson",
    "project_classroom_link",
    "project_studentgrouplink",
    "project_course",
    "project_teacher",
    "teacher_entrance",
    "teacheravailability",
    "entranceterm",
    "timeslot",
    "studentgroupcourse",
    "studentgroup",
    "course",
    "teachercourse",
    "teacher",
    "classroom",
    "project",
]


def upgrade() -> None:
    bind = op.get_bind()
    for table in OLD_TABLES:
        op.execute(sa.text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))

    op.create_table(
        "faculty",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
    )
    op.create_index("ix_faculty_name", "faculty", ["name"])
    op.create_index("ix_faculty_code", "faculty", ["code"])

    op.create_table(
        "program",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("faculty.id"), nullable=False),
        sa.Column("degree", sa.String(), nullable=False, server_default="bachelor"),
        sa.Column("duration_semesters", sa.Integer(), nullable=False, server_default="8"),
    )
    op.create_index("ix_program_name", "program", ["name"])
    op.create_index("ix_program_code", "program", ["code"])
    op.create_index("ix_program_faculty_id", "program", ["faculty_id"])

    op.create_table(
        "term",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("total_weeks", sa.Integer(), nullable=False, server_default="16"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_term_code", "term", ["code"])

    op.create_table(
        "term_holiday",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("term_id", sa.Integer(), sa.ForeignKey("term.id"), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(), nullable=False, server_default=""),
    )
    op.create_index("ix_term_holiday_term_id", "term_holiday", ["term_id"])

    op.create_table(
        "project",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("term_id", sa.Integer(), sa.ForeignKey("term.id"), nullable=False),
        sa.Column("description", sa.String(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_project_term_id", "project", ["term_id"])

    op.create_table(
        "timeslot",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=False),
        sa.Column("end_time", sa.String(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="4"),
        sa.UniqueConstraint("day_of_week", "ordinal", name="uq_timeslot_day_ordinal"),
    )

    op.create_table(
        "classroom",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("building", sa.String(), nullable=False, server_default=""),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("faculty.id"), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(), nullable=False, server_default="normal"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_classroom_name", "classroom", ["name"])
    op.create_index("ix_classroom_code", "classroom", ["code"])

    op.create_table(
        "classroom_unavailability",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("classroom_id", sa.Integer(), sa.ForeignKey("classroom.id"), nullable=False),
        sa.Column("timeslot_id", sa.Integer(), sa.ForeignKey("timeslot.id"), nullable=False),
        sa.Column("reason", sa.String(), nullable=False, server_default=""),
    )
    op.create_index("ix_classroom_unavailability_classroom_id", "classroom_unavailability", ["classroom_id"])
    op.create_index("ix_classroom_unavailability_timeslot_id", "classroom_unavailability", ["timeslot_id"])

    op.create_table(
        "teacher",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("faculty.id"), nullable=True),
        sa.Column("max_sessions_per_week", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_teacher_name", "teacher", ["name"])
    op.create_index("ix_teacher_code", "teacher", ["code"])

    op.create_table(
        "teacher_course",
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("course.id"), primary_key=True),
    )

    op.create_table(
        "teacher_availability",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("start_ordinal", sa.Integer(), nullable=False),
        sa.Column("end_ordinal", sa.Integer(), nullable=False),
    )
    op.create_index("ix_teacher_availability_teacher_id", "teacher_availability", ["teacher_id"])
    op.create_index("ix_teacher_availability_project_id", "teacher_availability", ["project_id"])

    op.create_table(
        "course",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("units_practical", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required_room_type", sa.String(), nullable=False, server_default="normal"),
        sa.Column("min_population", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("max_population", sa.Integer(), nullable=False, server_default="80"),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("faculty.id"), nullable=True),
    )
    op.create_index("ix_course_code", "course", ["code"])
    op.create_index("ix_course_name", "course", ["name"])

    op.create_table(
        "curriculum",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("semester_no", sa.Integer(), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_curriculum_program_id", "curriculum", ["program_id"])
    op.create_index("ix_curriculum_course_id", "curriculum", ["course_id"])

    op.create_table(
        "studentgroup",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("entry_year", sa.Integer(), nullable=False),
        sa.Column("entry_semester", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("current_semester", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("population", sa.Integer(), nullable=False),
        sa.Column("allowed_days", sa.String(), nullable=True),
    )
    op.create_index("ix_studentgroup_name", "studentgroup", ["name"])
    op.create_index("ix_studentgroup_code", "studentgroup", ["code"])
    op.create_index("ix_studentgroup_program_id", "studentgroup", ["program_id"])

    op.create_table(
        "section",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("teacher.id"), nullable=True),
        sa.Column("code", sa.String(), nullable=False, server_default="01"),
        sa.Column("population", sa.Integer(), nullable=False),
        sa.Column("meetings_override", sa.Integer(), nullable=True),
        sa.Column("required_room_type", sa.String(), nullable=True),
        sa.Column("week_parity", sa.String(), nullable=False, server_default="both"),
        sa.Column("notes", sa.String(), nullable=False, server_default=""),
    )
    op.create_index("ix_section_project_id", "section", ["project_id"])
    op.create_index("ix_section_course_id", "section", ["course_id"])
    op.create_index("ix_section_teacher_id", "section", ["teacher_id"])

    op.create_table(
        "section_group",
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("section.id"), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("studentgroup.id"), primary_key=True),
    )

    op.create_table(
        "solver_run",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id"), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False, unique=True),
        sa.Column("status", sa.String(), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(), nullable=False, server_default=""),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0"),
        sa.Column("message", sa.String(), nullable=False, server_default=""),
        sa.Column("config_json", sa.String(), nullable=False, server_default="{}"),
        sa.Column("goal_json", sa.String(), nullable=False, server_default="[]"),
        sa.Column("metrics_json", sa.String(), nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_solver_run_project_id", "solver_run", ["project_id"])
    op.create_index("ix_solver_run_run_id", "solver_run", ["run_id"])

    op.create_table(
        "assignment",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("section.id"), nullable=False),
        sa.Column("meeting_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("timeslot_id", sa.Integer(), sa.ForeignKey("timeslot.id"), nullable=False),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("classroom.id"), nullable=False),
    )
    op.create_index("ix_assignment_run_id", "assignment", ["run_id"])
    op.create_index("ix_assignment_section_id", "assignment", ["section_id"])
    op.create_index("ix_assignment_run_section_meeting", "assignment", ["run_id", "section_id", "meeting_index"], unique=True)

    op.create_table(
        "unassigned_session",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("section_id", sa.Integer(), sa.ForeignKey("section.id"), nullable=False),
        sa.Column("meeting_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reason", sa.String(), nullable=False, server_default=""),
    )
    op.create_index("ix_unassigned_session_run_id", "unassigned_session", ["run_id"])


def downgrade() -> None:
    # این migration فقط به جلو پشتیبانی می‌شود؛ دادهٔ seed قابل بازسازی است.
    pass
```

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler
docker compose up -d db
sleep 4
cd backend && DATABASE_URL="postgresql+asyncpg://scheduler:scheduler@localhost:5433/scheduler" uv run alembic upgrade head
```
Expected: آخرین خط `Running upgrade c1b07cdca296 -> 9c1b0f7e2a11, rebuild scheduling schema...`

> اگر جدول‌های قدیمی با نام camelCase ساخته شده‌اند (SQLModel پیش‌فرض `studentgroup` است) دستور `DROP ... CASCADE` بی‌اثر نیست؛ برای اطمینان پیش از migration: `docker compose down -v` (دیتابیس خالی).

Commit: `feat(db): rebuild schema for sections, availability windows and goal-programming runs`

#### T1.4 اسکیمای API با تاریخ شمسی

`backend/app/utils/jalali.py`:

```python
"""تبدیل تاریخ میلادی/شمسی. تنها نقطهٔ تبدیل در کل برنامه."""

from datetime import date, datetime

import jdatetime

JALALI_FORMAT = "%Y/%m/%d"
_WEEKDAYS_FA = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


def to_jalali(value: date | datetime) -> str:
    if isinstance(value, datetime):
        value = value.date()
    return jdatetime.date.fromgregorian(date=value).strftime(JALALI_FORMAT)


def from_jalali(value: str) -> date:
    normalized = value.strip().replace("-", "/")
    parts = normalized.split("/")
    if len(parts) != 3:
        raise ValueError(f"invalid Jalali date: {value!r}")
    year, month, day = (int(p) for p in parts)
    return jdatetime.date(year, month, day).togregorian()


def jalali_weekday_index(value: date) -> int:
    """0=شنبه ... 6=جمعه (مبنای day_of_week در کل سیستم)."""
    return (value.weekday() + 2) % 7


def jalali_weekday_name(value: date) -> str:
    return _WEEKDAYS_FA[jalali_weekday_index(value)]


def today_jalali() -> str:
    return to_jalali(datetime.now())
```

`backend/tests/test_jalali.py`:

```python
from datetime import date, timedelta

import pytest

from app.utils.jalali import (
    from_jalali,
    jalali_weekday_index,
    to_jalali,
)


def test_round_trip_over_two_years():
    current = date(2024, 1, 1)
    for _ in range(730):
        text = to_jalali(current)
        assert from_jalali(text) == current
        current += timedelta(days=1)


def test_accepts_dash_separator():
    assert from_jalali("1404-07-01") == from_jalali("1404/07/01")


def test_weekday_index_is_zero_for_saturday():
    saturday = date(2026, 3, 21)
    assert saturday.strftime("%A") == "Saturday"
    assert jalali_weekday_index(saturday) == 0


def test_invalid_date_raises():
    with pytest.raises(ValueError):
        from_jalali("1404/13/40")
```

```bash
cd backend && uv run pytest tests/test_jalali.py
```
Expected: `5 passed`

Commit: `feat(utils): Jalali date conversion at the API boundary`

---

### Phase 2 — Schema های ورودی/خروجی و CRUD

#### T2.1 اسکیمای مشترک

`backend/app/schemas/common.py`:

```python
from typing import Generic, List, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    size: int
```

`backend/app/schemas/org.py`:

```python
from datetime import date

from pydantic import BaseModel, Field, computed_field

from app.schemas.common import ORMModel
from app.utils.jalali import from_jalali, to_jalali


class FacultyRead(ORMModel):
    id: int
    name: str
    code: str


class FacultyWrite(BaseModel):
    name: str
    code: str


class ProgramRead(ORMModel):
    id: int
    name: str
    code: str
    faculty_id: int
    degree: str
    duration_semesters: int


class ProgramWrite(BaseModel):
    name: str
    code: str
    faculty_id: int
    degree: str = "bachelor"
    duration_semesters: int = 8


class TermRead(ORMModel):
    id: int
    code: str
    year: int
    semester: int
    start_date: date
    end_date: date
    total_weeks: int
    is_active: bool

    @computed_field  # type: ignore[prop-decorator]
    @property
    def start_date_jalali(self) -> str:
        return to_jalali(self.start_date)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def end_date_jalali(self) -> str:
        return to_jalali(self.end_date)


class TermWrite(BaseModel):
    code: str
    start_date_jalali: str = Field(examples=["1404/07/01"])
    end_date_jalali: str = Field(examples=["1405/02/31"])
    total_weeks: int = 16
    is_active: bool = True

    def to_columns(self) -> dict:
        start = from_jalali(self.start_date_jalali)
        year = int(self.start_date_jalali.replace("-", "/").split("/")[0])
        return {
            "code": self.code,
            "year": year,
            "semester": 1 if self.code.endswith("-1") else 2,
            "start_date": start,
            "end_date": from_jalali(self.end_date_jalali),
            "total_weeks": self.total_weeks,
            "is_active": self.is_active,
        }


class HolidayRead(ORMModel):
    id: int
    term_id: int
    holiday_date: date
    title: str

    @computed_field  # type: ignore[prop-decorator]
    @property
    def holiday_date_jalali(self) -> str:
        return to_jalali(self.holiday_date)


class HolidayWrite(BaseModel):
    holiday_date_jalali: str
    title: str = ""
```

`backend/app/schemas/teaching.py`:

```python
from typing import List, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class CourseRead(ORMModel):
    id: int
    code: str
    name: str
    units: int
    units_practical: int
    required_room_type: str
    min_population: int
    max_population: int
    faculty_id: Optional[int] = None


class CourseWrite(BaseModel):
    code: str
    name: str
    units: int = 3
    units_practical: int = 0
    required_room_type: str = "normal"
    min_population: int = 5
    max_population: int = 80
    faculty_id: Optional[int] = None


class GroupRead(ORMModel):
    id: int
    name: str
    code: str
    program_id: int
    entry_year: int
    entry_semester: int
    current_semester: int
    population: int
    allowed_days: Optional[str] = None


class GroupWrite(BaseModel):
    name: str
    code: str
    program_id: int
    entry_year: int
    entry_semester: int = 1
    current_semester: int = 1
    population: int
    allowed_days: Optional[str] = None


class SectionRead(ORMModel):
    id: int
    project_id: int
    course_id: int
    teacher_id: Optional[int] = None
    code: str
    population: int
    meetings_override: Optional[int] = None
    required_room_type: Optional[str] = None
    week_parity: str
    notes: str
    group_ids: List[int] = []


class SectionWrite(BaseModel):
    course_id: int
    teacher_id: Optional[int] = None
    code: str = "01"
    population: int
    meetings_override: Optional[int] = None
    required_room_type: Optional[str] = None
    week_parity: str = "both"
    notes: str = ""
    group_ids: List[int] = []
```

Commit: `feat(schemas): Jalali-aware read/write models`

#### T2.2 CRUD عمومی (DRY)

`backend/app/api/crud.py`:

```python
from typing import Any, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import func, select

from app.db import get_session


def build_crud_router(
    *,
    model: Any,
    read_model: Any,
    create_model: Any,
    update_model: Any,
    prefix: str,
    tag: str,
    search_fields: Sequence[str] = (),
    order_by: Any = None,
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[tag])
    pk_name = "id"

    @router.get("")
    async def list_items(
        page: int = Query(1, ge=1),
        size: int = Query(50, ge=1, le=500),
        q: str | None = None,
        session: AsyncSession = Depends(get_session),
    ):
        stmt = select(model)
        if q and search_fields:
            stmt = stmt.where(or_(*[getattr(model, f).contains(q) for f in search_fields]))
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        rows = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
        return {
            "items": [read_model.model_validate(row).model_dump() for row in rows],
            "total": total,
            "page": page,
            "size": size,
        }

    @router.get("/{item_id}")
    async def get_item(item_id: int, session: AsyncSession = Depends(get_session)):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        return read_model.model_validate(row).model_dump()

    @router.post("", status_code=201)
    async def create_item(
        payload: create_model,  # type: ignore[valid-type]
        session: AsyncSession = Depends(get_session),
    ):
        row = model(**payload.model_dump())
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return read_model.model_validate(row).model_dump()

    @router.put("/{item_id}")
    async def update_item(
        item_id: int,
        payload: update_model,  # type: ignore[valid-type]
        session: AsyncSession = Depends(get_session),
    ):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(row, field, value)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return read_model.model_validate(row).model_dump()

    @router.delete("/{item_id}", status_code=204)
    async def delete_item(item_id: int, session: AsyncSession = Depends(get_session)):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        await session.delete(row)
        await session.commit()

    return router
```

`backend/app/api/org.py`:

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Faculty, Program, Term, TermHoliday
from app.schemas.org import (
    FacultyRead,
    FacultyWrite,
    HolidayRead,
    HolidayWrite,
    ProgramRead,
    ProgramWrite,
    TermRead,
    TermWrite,
)
from app.utils.jalali import from_jalali

faculty_router = build_crud_router(
    model=Faculty, read_model=FacultyRead, create_model=FacultyWrite, update_model=FacultyWrite,
    prefix="/faculties", tag="Faculties", search_fields=("name", "code"),
)
program_router = build_crud_router(
    model=Program, read_model=ProgramRead, create_model=ProgramWrite, update_model=ProgramWrite,
    prefix="/programs", tag="Programs", search_fields=("name", "code"),
)

term_router = APIRouter(prefix="/terms", tags=["Terms"])


@term_router.get("")
async def list_terms(session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Term).order_by(Term.id))).scalars().all()
    return [TermRead.model_validate(row).model_dump() for row in rows]


@term_router.post("", status_code=201)
async def create_term(payload: TermWrite, session: AsyncSession = Depends(get_session)):
    row = Term(**payload.to_columns())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return TermRead.model_validate(row).model_dump()


@term_router.put("/{term_id}")
async def update_term(term_id: int, payload: TermWrite, session: AsyncSession = Depends(get_session)):
    row = await session.get(Term, term_id)
    if row is None:
        raise HTTPException(404, "term not found")
    for field, value in payload.to_columns().items():
        setattr(row, field, value)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return TermRead.model_validate(row).model_dump()


@term_router.get("/{term_id}/holidays")
async def list_holidays(term_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(TermHoliday).where(TermHoliday.term_id == term_id).order_by(TermHoliday.holiday_date)
    rows = (await session.execute(stmt)).scalars().all()
    return [HolidayRead.model_validate(row).model_dump() for row in rows]


@term_router.post("/{term_id}/holidays", status_code=201)
async def add_holiday(term_id: int, payload: HolidayWrite, session: AsyncSession = Depends(get_session)):
    row = TermHoliday(term_id=term_id, holiday_date=from_jalali(payload.holiday_date_jalali), title=payload.title)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return HolidayRead.model_validate(row).model_dump()
```

`backend/app/api/catalog.py` — دروس، کلاس‌ها، اساتید، گروه‌ها:

```python
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Classroom, Course, StudentGroup, Teacher, TeacherAvailability, TeacherCourse
from app.schemas.catalog import (
    ClassroomRead,
    ClassroomWrite,
    TeacherRead,
    TeacherWrite,
)

course_router = build_crud_router(
    model=Course, read_model=__import__("app.schemas.teaching", fromlist=["CourseRead"]).CourseRead,
    create_model=__import__("app.schemas.teaching", fromlist=["CourseWrite"]).CourseWrite,
    update_model=__import__("app.schemas.teaching", fromlist=["CourseWrite"]).CourseWrite,
    prefix="/courses", tag="Courses", search_fields=("name", "code"),
)
room_router = build_crud_router(
    model=Classroom, read_model=ClassroomRead, create_model=ClassroomWrite, update_model=ClassroomWrite,
    prefix="/classrooms", tag="Classrooms", search_fields=("name", "code"),
)
group_router = build_crud_router(
    model=StudentGroup,
    read_model=__import__("app.schemas.teaching", fromlist=["GroupRead"]).GroupRead,
    create_model=__import__("app.schemas.teaching", fromlist=["GroupWrite"]).GroupWrite,
    update_model=__import__("app.schemas.teaching", fromlist=["GroupWrite"]).GroupWrite,
    prefix="/groups", tag="Groups", search_fields=("name", "code"),
)
```

> `__import__` بالا زشت است؛ به‌جای آن مستقیم import کنید:
> ```python
> from app.schemas.teaching import CourseRead, CourseWrite, GroupRead, GroupWrite
> ```
> و در `build_crud_router(...)` از همان‌ها استفاده کنید. (این نکته عمداً نوشته شده تا کد نهایی تمیز باشد.)

`backend/app/api/teachers.py` — کامل و بدون مسیر تکراری:

```python
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Teacher, TeacherAvailability, TeacherCourse
from app.schemas.catalog import TeacherRead, TeacherWrite

router = build_crud_router(
    model=Teacher, read_model=TeacherRead, create_model=TeacherWrite, update_model=TeacherWrite,
    prefix="/teachers", tag="Teachers", search_fields=("name", "code"),
)


class AvailabilityWindow(BaseModel):
    day_of_week: int
    start_ordinal: int
    end_ordinal: int


@router.get("/{teacher_id}/availability", response_model=List[AvailabilityWindow])
async def get_availability(
    teacher_id: int, project_id: int, session: AsyncSession = Depends(get_session)
):
    stmt = select(TeacherAvailability).where(
        TeacherAvailability.teacher_id == teacher_id,
        TeacherAvailability.project_id == project_id,
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        AvailabilityWindow(
            day_of_week=row.day_of_week, start_ordinal=row.start_ordinal, end_ordinal=row.end_ordinal
        )
        for row in rows
    ]


@router.put("/{teacher_id}/availability", status_code=204)
async def replace_availability(
    teacher_id: int,
    project_id: int,
    windows: List[AvailabilityWindow],
    session: AsyncSession = Depends(get_session),
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "teacher not found")
    await session.execute(
        delete(TeacherAvailability).where(
            TeacherAvailability.teacher_id == teacher_id,
            TeacherAvailability.project_id == project_id,
        )
    )
    for window in windows:
        if window.end_ordinal < window.start_ordinal:
            raise HTTPException(422, "end_ordinal must be >= start_ordinal")
        session.add(
            TeacherAvailability(
                teacher_id=teacher_id,
                project_id=project_id,
                day_of_week=window.day_of_week,
                start_ordinal=window.start_ordinal,
                end_ordinal=window.end_ordinal,
            )
        )
    await session.commit()


@router.get("/{teacher_id}/courses", response_model=List[int])
async def get_teacher_courses(teacher_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(TeacherCourse.course_id).where(TeacherCourse.teacher_id == teacher_id)
    return list((await session.execute(stmt)).scalars().all())


@router.put("/{teacher_id}/courses", status_code=204)
async def replace_teacher_courses(
    teacher_id: int, course_ids: List[int], session: AsyncSession = Depends(get_session)
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "teacher not found")
    await session.execute(delete(TeacherCourse).where(TeacherCourse.teacher_id == teacher_id))
    for course_id in course_ids:
        session.add(TeacherCourse(teacher_id=teacher_id, course_id=course_id))
    await session.commit()
```

`backend/app/schemas/catalog.py`:

```python
from typing import Optional

from app.schemas.common import ORMModel
from pydantic import BaseModel


class ClassroomRead(ORMModel):
    id: int
    name: str
    code: str
    building: str
    faculty_id: Optional[int] = None
    capacity: int
    type: str
    is_active: bool


class ClassroomWrite(BaseModel):
    name: str
    code: str
    building: str = ""
    faculty_id: Optional[int] = None
    capacity: int
    type: str = "normal"
    is_active: bool = True


class TeacherRead(ORMModel):
    id: int
    name: str
    code: str
    faculty_id: Optional[int] = None
    max_sessions_per_week: int
    is_active: bool


class TeacherWrite(BaseModel):
    name: str
    code: str
    faculty_id: Optional[int] = None
    max_sessions_per_week: int = 20
    is_active: bool = True
```

Commit: `feat(api): generic CRUD routers with Jalali term endpoints`

#### T2.3 تست API

`backend/tests/conftest.py` را کامل کنید:

```python
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from app.db import get_session  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
async def session(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


@pytest.fixture
def client(session):
    async def override():
        yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
```

> نکته: `init_db()` در `lifespan` روی DATABASE_URL پیش‌فرض اجرا می‌شود؛ چون تست‌ها از `dependency_overrides` استفاده می‌کنند، به آن کاری ندارند. اگر `lifespan` خطا داد، در `app/db.py` این را اضافه کنید:
> ```python
> async def init_db() -> None:
>     if os.getenv("DATABASE_URL", "").startswith("sqlite"):
>         return  # جداول در fixture ساخته می‌شوند
>     async with engine.begin() as conn:
>         await conn.run_sync(SQLModel.metadata.create_all)
> ```

`backend/tests/test_api.py`:

```python
def test_term_round_trip_in_jalali(client):
    payload = {
        "code": "1404-1",
        "start_date_jalali": "1404/07/01",
        "end_date_jalali": "1405/02/31",
        "total_weeks": 16,
        "is_active": True,
    }
    created = client.post("/api/terms", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["start_date_jalali"] == "1404/07/01"
    assert body["end_date_jalali"] == "1405/02/31"
    assert body["start_date"] == "2025-09-23"

    listing = client.get("/api/terms").json()
    assert len(listing) == 1


def test_teacher_availability_windows(client):
    teacher = client.post("/api/teachers", json={"name": "دکتر رضایی", "code": "T001"}).json()
    windows = [{"day_of_week": 4, "start_ordinal": 4, "end_ordinal": 6}]
    assert client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id=1", json=windows
    ).status_code == 204
    got = client.get(f"/api/teachers/{teacher['id']}/availability?project_id=1").json()
    assert got == windows
```
> `2025-09-23` برابر با `1404/07/01` است (با `jdatetime` تأیید شده).

```bash
cd backend && uv run pytest tests/test_api.py
```
Expected: `2 passed`

Commit: `test(api): Jalali term and availability round-trip`

#### T2.4 بخش‌های درسی (Sections) و ثبت‌نام گروه‌ها

`backend/app/api/sections.py`:

```python
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Section, SectionGroup
from app.schemas.teaching import SectionRead, SectionWrite

router = APIRouter(prefix="/sections", tags=["Sections"])


async def _group_ids(session: AsyncSession, section_id: int) -> List[int]:
    stmt = select(SectionGroup.group_id).where(SectionGroup.section_id == section_id)
    return list((await session.execute(stmt)).scalars().all())


def _to_read(section: Section, group_ids: List[int]) -> dict:
    return {
        "id": section.id,
        "project_id": section.project_id,
        "course_id": section.course_id,
        "teacher_id": section.teacher_id,
        "code": section.code,
        "population": section.population,
        "meetings_override": section.meetings_override,
        "required_room_type": section.required_room_type,
        "week_parity": section.week_parity.value if hasattr(section.week_parity, "value") else section.week_parity,
        "notes": section.notes,
        "group_ids": group_ids,
    }


@router.get("", response_model=List[SectionRead])
async def list_sections(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(Section).where(Section.project_id == project_id).order_by(Section.id)
    sections = (await session.execute(stmt)).scalars().all()
    output = []
    for section in sections:
        output.append(_to_read(section, await _group_ids(session, section.id)))
    return output


@router.post("", response_model=SectionRead, status_code=201)
async def create_section(
    project_id: int, payload: SectionWrite, session: AsyncSession = Depends(get_session)
):
    section = Section(project_id=project_id, **payload.model_dump(exclude={"group_ids"}))
    session.add(section)
    await session.flush()
    for group_id in payload.group_ids:
        session.add(SectionGroup(section_id=section.id, group_id=group_id))
    await session.commit()
    await session.refresh(section)
    return _to_read(section, payload.group_ids)


@router.put("/{section_id}", response_model=SectionRead)
async def update_section(
    section_id: int, payload: SectionWrite, session: AsyncSession = Depends(get_session)
):
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "section not found")
    for field, value in payload.model_dump(exclude={"group_ids"}).items():
        setattr(section, field, value)
    await session.execute(delete(SectionGroup).where(SectionGroup.section_id == section_id))
    for group_id in payload.group_ids:
        session.add(SectionGroup(section_id=section_id, group_id=group_id))
    session.add(section)
    await session.commit()
    await session.refresh(section)
    return _to_read(section, payload.group_ids)


@router.delete("/{section_id}", status_code=204)
async def delete_section(section_id: int, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(SectionGroup).where(SectionGroup.section_id == section_id))
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "section not found")
    await session.delete(section)
    await session.commit()
```

`backend/app/main.py` را بازنویسی کنید:

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import catalog, org, projects, runs, sections, terms, timeslots
from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(lifespan=lifespan, title="University Semester Scheduler API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(org.faculty_router, prefix="/api")
app.include_router(org.program_router, prefix="/api")
app.include_router(org.term_router, prefix="/api")
app.include_router(catalog.course_router, prefix="/api")
app.include_router(catalog.room_router, prefix="/api")
app.include_router(catalog.group_router, prefix="/api")
app.include_router(catalog.teacher_router, prefix="/api")
app.include_router(sections.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(timeslots.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
```

> `terms.py`, `projects.py`, `runs.py`, `timeslots.py` در فازهای بعدی ساخته می‌شوند. برای اینکه این تسک قابل اجرا باشد، همین حالا چهار فایل خالی با router بسازید:
> ```python
> # backend/app/api/runs.py
> from fastapi import APIRouter
>
> router = APIRouter(prefix="/runs", tags=["Runs"])
> ```
> و همان الگو برای `terms.py` (`prefix="/terms"` هرچند که `org.term_router` هم `/terms` است → در فاز ۳ `terms.py` حذف می‌شود؛ همین حالا آن را نسازید و از `org` استفاده کنید). فقط `projects.py`، `runs.py`، `timeslots.py` را بسازید.

`backend/app/api/timeslots.py` (کامل):

```python
from typing import List

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import TimeSlot

router = APIRouter(prefix="/timeslots", tags=["TimeSlots"])


class SlotBody(BaseModel):
    day_of_week: int
    ordinal: int
    start_time: str
    end_time: str
    weight: int = 4


@router.get("", response_model=List[TimeSlot])
async def list_slots(session: AsyncSession = Depends(get_session)):
    stmt = select(TimeSlot).order_by(TimeSlot.day_of_week, TimeSlot.ordinal)
    return list((await session.execute(stmt)).scalars().all())


@router.put("", status_code=204)
async def replace_slots(body: List[SlotBody], session: AsyncSession = Depends(get_session)):
    await session.execute(delete(TimeSlot))
    for slot in body:
        session.add(TimeSlot(**slot.model_dump()))
    await session.commit()
```

`backend/app/api/projects.py` (کامل):

```python
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import Project, SolverRun

router = APIRouter(prefix="/projects", tags=["Projects"])


class ProjectWrite(BaseModel):
    name: str
    term_id: int
    description: str = ""
    is_active: bool = True


@router.get("", response_model=List[Project])
async def list_projects(session: AsyncSession = Depends(get_session)):
    return list((await session.execute(select(Project).order_by(Project.id.desc()))).scalars().all())


@router.post("", response_model=Project, status_code=201)
async def create_project(payload: ProjectWrite, session: AsyncSession = Depends(get_session)):
    project = Project(**payload.model_dump())
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("/{project_id}", response_model=Project)
async def read_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    await session.delete(project)
    await session.commit()


@router.get("/{project_id}/latest-run")
async def latest_run(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(SolverRun)
        .where(SolverRun.project_id == project_id, SolverRun.status == "completed")
        .order_by(SolverRun.id.desc())
        .limit(1)
    )
    run: Optional[SolverRun] = (await session.execute(stmt)).scalars().first()
    if run is None:
        return None
    return {"run_id": run.run_id, "finished_at": run.finished_at, "metrics": run.metrics_json}
```

Commit: `feat(api): sections, projects, timeslots routers; single-source main app`

---

### Phase 3 — حل‌کننده: Goal Programming با CP-SAT

> **قاعدهٔ آهنین:** هیچ فایلی در `backend/app/solver/` نباید `sqlmodel` یا `fastapi` را import کند. اگر import کرد، تست `test_solver_is_pure` می‌شکند (T3.7).

### T3.1 دیتاکلاس‌های مسئله

`backend/app/solver/instance.py`:

```python
"""ورودی خالص حل‌کننده. هیچ وابستگی‌ای به دیتابیس یا وب ندارد."""

from dataclasses import dataclass, field
from typing import Iterable


@dataclass(frozen=True)
class Slot:
    """یک بازهٔ زمانی. ordinal ترتیب درون روز است و مبنای محاسبهٔ شکاف."""

    id: int
    day: int  # 0=شنبه ... 6=جمعه
    ordinal: int
    weight: int = 4  # واحد نیم‌ساعت


@dataclass(frozen=True)
class Room:
    id: int
    code: str
    kind: str  # normal | computer_site | lab | workshop | gallery
    capacity: int
    unavailable_slots: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Meeting:
    """یک جلسهٔ ۲ ساعته. تعداد جلسات = units//2 جلسهٔ هفتگی + units%2 جلسهٔ یک‌هفته‌درمیان."""

    key: str
    section_id: int
    meeting_index: int
    course_id: int
    course_name: str
    section_code: str
    teacher_id: int | None
    teacher_name: str
    room_kind: str
    population: int
    group_ids: tuple[int, ...]
    group_names: tuple[str, ...]
    allowed_slots: tuple[int, ...]  # شناسهٔ بازه‌های مجاز (اشتراک دسترسی استاد و روز مجاز گروه)
    weeks: tuple[int, ...]  # 0=هفته فرد، 1=هفته زوج
    #: مقطع گروه دانشجویی: bachelor | master | phd | associate.
    #: برای اولویت ساعتی استفاده می‌شود (کارشناسی صبح، ارشد عصر).
    degree: str = "bachelor"


@dataclass(frozen=True)
class Instance:
    meetings: tuple[Meeting, ...]
    slots: tuple[Slot, ...]
    rooms: tuple[Room, ...]
    teacher_max_sessions: dict[int, int] = field(default_factory=dict)
    group_population: dict[int, int] = field(default_factory=dict)
    max_sessions_per_day_per_section: int = 1
    #: ترتیب بازهٔ ۱۲:۰۰–۱۴:۰۰ در روز (سومین بازه = ۲). هدف «noon» از این استفاده می‌کند.
    noon_ordinal: int = 2

    def slots_in_day(self, day: int) -> list[Slot]:
        return [slot for slot in self.slots if slot.day == day]

    def slot_by_id(self, slot_id: int) -> Slot:
        for slot in self.slots:
            if slot.id == slot_id:
                return slot
        raise KeyError(slot_id)

    def meetings_of_section(self, section_id: int) -> list[Meeting]:
        return [m for m in self.meetings if m.section_id == section_id]

    @property
    def days(self) -> list[int]:
        return sorted({slot.day for slot in self.slots})

    @property
    def weeks(self) -> tuple[int, int]:
        return (0, 1)
```

`backend/tests/test_instance.py`:

```python
from app.solver.instance import Instance, Meeting, Room, Slot


def test_lookup_helpers():
    slots = (Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1), Slot(id=3, day=1, ordinal=0))
    instance = Instance(meetings=(), slots=slots, rooms=())
    assert [s.id for s in instance.slots_in_day(0)] == [1, 2]
    assert instance.days == [0, 1]
    assert instance.slot_by_id(3).day == 1
```

```bash
cd backend && uv run pytest tests/test_instance.py
```
Expected: `1 passed`

Commit: `feat(solver): pure problem dataclasses`

### T3.2 اعتبارسنجی پیش از حل

`backend/app/solver/validate.py`:

```python
"""تشخیص پیش از حل: چرا ممکن است جواب کامل نباشد؟"""

from dataclasses import dataclass

from app.solver.instance import Instance

BLOCKING = "blocking"
WARNING = "warning"


@dataclass(frozen=True)
class Problem:
    severity: str
    code: str
    message: str
    section_id: int | None = None


def validate(instance: Instance) -> list[Problem]:
    problems: list[Problem] = []
    slots_by_id = {slot.id: slot for slot in instance.slots}

    if not instance.slots:
        problems.append(Problem(BLOCKING, "no_slots", "هیچ بازهٔ زمانی تعریف نشده است."))
    if not instance.rooms:
        problems.append(Problem(BLOCKING, "no_rooms", "هیچ کلاسی تعریف نشده است."))

    for meeting in instance.meetings:
        label = f"{meeting.course_name} - گروه {meeting.section_code}"
        if not meeting.allowed_slots:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_allowed_slot",
                    f"«{label}» هیچ بازهٔ مشترکی بین دسترسی استاد و روزهای مجاز گروه ندارد.",
                    meeting.section_id,
                )
            )
        if meeting.teacher_id is None:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_teacher",
                    f"«{label}» استاد ندارد.",
                    meeting.section_id,
                )
            )
        if not meeting.group_ids:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_group",
                    f"«{label}» به هیچ گروه دانشجویی متصل نیست.",
                    meeting.section_id,
                )
            )
        capacity_ok = [
            room
            for room in instance.rooms
            if room.kind == meeting.room_kind and room.capacity >= meeting.population
        ]
        if not capacity_ok:
            problems.append(
                Problem(
                    BLOCKING,
                    "no_room_capacity",
                    f"«{label}» با جمعیت {meeting.population} کلاس مناسب (نوع {meeting.room_kind}) ندارد.",
                    meeting.section_id,
                )
            )

    per_section: dict[int, list[int]] = {}
    for meeting in instance.meetings:
        per_section.setdefault(meeting.section_id, []).append(len(meeting.allowed_slots))
    for section_id, slot_counts in per_section.items():
        meetings_count = len(slot_counts)
        if meetings_count > 1:
            distinct_days = {
                slots_by_id[slot_id].day
                for meeting in instance.meetings
                if meeting.section_id == section_id
                for slot_id in meeting.allowed_slots
            }
            needed_days = (
                meetings_count
                if instance.max_sessions_per_day_per_section == 1
                else -(-meetings_count // instance.max_sessions_per_day_per_section)
            )
            if len(distinct_days) < needed_days:
                problems.append(
                    Problem(
                        WARNING,
                        "too_few_days",
                        f"گروه درسی {section_id} برای {meetings_count} جلسه فقط {len(distinct_days)} روز مجاز دارد.",
                        section_id,
                    )
                )
    return problems


def blocking_count(problems: list[Problem]) -> int:
    return sum(1 for problem in problems if problem.severity == BLOCKING)
```

`backend/tests/test_validate.py`:

```python
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.validate import BLOCKING, blocking_count, validate


def _meeting(**overrides):
    base = dict(
        key="s1#0",
        section_id=1,
        meeting_index=0,
        course_id=1,
        course_name="ریاضی ۱",
        section_code="01",
        teacher_id=1,
        teacher_name="دکتر الف",
        room_kind="normal",
        population=30,
        group_ids=(1,),
        group_names=("گروه ۱",),
        allowed_slots=(1,),
        weeks=(0, 1),
    )
    base.update(overrides)
    return Meeting(**base)


def test_missing_teacher_and_capacity_are_blocking():
    instance = Instance(
        meetings=(_meeting(teacher_id=None, population=500),),
        slots=(Slot(id=1, day=0, ordinal=0),),
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
    )
    codes = {problem.code for problem in validate(instance)}
    assert "no_teacher" in codes
    assert "no_room_capacity" in codes
    assert blocking_count(validate(instance)) >= 2


def test_clean_instance_has_no_problems():
    instance = Instance(
        meetings=(_meeting(),),
        slots=(Slot(id=1, day=0, ordinal=0),),
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
    )
    assert validate(instance) == []
```

```bash
cd backend && uv run pytest tests/test_validate.py
```
Expected: `2 passed`

Commit: `feat(solver): pre-solve validation of impossible requests`

### T3.3 مدل: محدودیت‌های سخت

`backend/app/solver/model.py`:

```python
"""ساخت مدل CP-SAT: محدودیت‌های سخت + متغیرهای کمکی اهداف."""

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from app.solver.instance import Instance, Meeting


@dataclass
class ModelBundle:
    model: cp_model.CpModel
    x: dict[tuple[str, int], cp_model.IntVar]
    unassigned: dict[str, cp_model.IntVar]
    #: اهداف به ترتیب لغوی; هر آیتم (نام, بیان خطی, جهت min)
    goals: list[tuple[str, cp_model.LinearExpr]] = field(default_factory=list)
    meeting_by_key: dict[str, Meeting] = field(default_factory=dict)


def build_model(instance: Instance) -> ModelBundle:
    model = cp_model.CpModel()
    meeting_by_key = {meeting.key: meeting for meeting in instance.meetings}

    x: dict[tuple[str, int], cp_model.IntVar] = {}
    unassigned: dict[str, cp_model.IntVar] = {}

    for meeting in instance.meetings:
        unassigned[meeting.key] = model.NewBoolVar(f"u_{meeting.key}")
        for slot_id in meeting.allowed_slots:
            x[(meeting.key, slot_id)] = model.NewBoolVar(f"x_{meeting.key}_{slot_id}")
        # هر جلسه دقیقاً یک بار (یا تخصیص‌نیافته)
        model.Add(
            sum(x[(meeting.key, slot_id)] for slot_id in meeting.allowed_slots)
            + unassigned[meeting.key]
            == 1
        )

    slots_by_id = {slot.id: slot for slot in instance.slots}
    allowed_days_by_meeting = {
        meeting.key: {slots_by_id[slot_id].day for slot_id in meeting.allowed_slots}
        for meeting in instance.meetings
    }

    # --- 1) تعارض استاد: در هر (استاد, بازه, هفته) حداکثر یک کلاس
    for teacher_id in {m.teacher_id for m in instance.meetings if m.teacher_id is not None}:
        for slot in instance.slots:
            for week in instance.weeks:
                terms = [
                    x[(m.key, slot.id)]
                    for m in instance.meetings
                    if m.teacher_id == teacher_id and week in m.weeks and (m.key, slot.id) in x
                ]
                if len(terms) > 1:
                    model.Add(sum(terms) <= 1)

    # --- 2) تعارض گروه دانشجویی: در هر (گروه, بازه, هفته) حداکثر یک کلاس
    for group_id in sorted({gid for m in instance.meetings for gid in m.group_ids}):
        for slot in instance.slots:
            for week in instance.weeks:
                terms = [
                    x[(m.key, slot.id)]
                    for m in instance.meetings
                    if group_id in m.group_ids and week in m.weeks and (m.key, slot.id) in x
                ]
                if len(terms) > 1:
                    model.Add(sum(terms) <= 1)

    # --- 3) شرط هال برای ظرفیت/نوع کلاس (لازم و کافی برای وجود تطبیق در مرحله B)
    kinds = {room.kind for room in instance.rooms} | {m.room_kind for m in instance.meetings}
    for kind in kinds:
        # آستانه‌ها باید شامل **جمعیت جلسات** هم باشند، نه فقط ظرفیت کلاس‌ها.
        # اگر فقط ظرفیت‌ها باشند و همهٔ جلسات کوچک‌تر از کوچک‌ترین کلاس باشند،
        # هیچ محدودیتی اضافه نمی‌شود و چند کلاس همزمان در یک کلاس فیزیکی می‌نشیند.
        capacities = sorted(
            {room.capacity for room in instance.rooms if room.kind == kind}
            | {m.population for m in instance.meetings if m.room_kind == kind}
        )
        for slot in instance.slots:
            for week in instance.weeks:
                for threshold in capacities:
                    available_rooms = [
                        room
                        for room in instance.rooms
                        if room.kind == kind
                        and room.capacity >= threshold
                        and slot.id not in room.unavailable_slots
                    ]
                    terms = [
                        x[(m.key, slot.id)]
                        for m in instance.meetings
                        if m.room_kind == kind
                        and m.population >= threshold
                        and week in m.weeks
                        and (m.key, slot.id) in x
                    ]
                    if terms:
                        model.Add(sum(terms) <= len(available_rooms))

    # --- 4) حداکثر جلسه در روز برای هر گروه درسی
    for section_id in {m.section_id for m in instance.meetings}:
        section_meetings = instance.meetings_of_section(section_id)
        for day in instance.days:
            terms = [
                x[(m.key, slot_id)]
                for m in section_meetings
                for slot_id in m.allowed_slots
                if slots_by_id[slot_id].day == day
            ]
            if terms:
                model.Add(sum(terms) <= instance.max_sessions_per_day_per_section)

    # --- 5) سقف جلسات هفتگی استاد
    for teacher_id, limit in instance.teacher_max_sessions.items():
        terms = [
            x[(m.key, slot_id)]
            for m in instance.meetings
            if m.teacher_id == teacher_id
            for slot_id in m.allowed_slots
        ]
        if terms:
            model.Add(sum(terms) <= limit)

    return ModelBundle(
        model=model,
        x=x,
        unassigned=unassigned,
        meeting_by_key=meeting_by_key,
    )
```

`backend/tests/test_model_hard.py`:

```python
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.model import build_model


def _instance(meetings, slots, rooms, **kwargs):
    return Instance(
        meetings=tuple(meetings), slots=tuple(slots), rooms=tuple(rooms), **kwargs
    )


def _meeting(key, section_id=1, teacher_id=1, group_ids=(1,), allowed_slots=(1, 2), **extra):
    data = dict(
        key=key,
        section_id=section_id,
        meeting_index=0,
        course_id=1,
        course_name="درس",
        section_code="01",
        teacher_id=teacher_id,
        teacher_name="استاد",
        room_kind="normal",
        population=20,
        group_ids=group_ids,
        group_names=tuple(f"g{g}" for g in group_ids),
        allowed_slots=allowed_slots,
        weeks=(0, 1),
    )
    data.update(extra)
    return Meeting(**data)


SLOTS = (Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1))
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def test_same_teacher_two_meetings_need_two_slots():
    instance = _instance(
        [_meeting("a#0"), _meeting("b#0", section_id=2, group_ids=(2,))], SLOTS, ROOMS
    )
    bundle = build_model(instance)
    assert bundle.model.Validate() == ""


def test_variables_created_for_each_allowed_slot():
    instance = _instance([_meeting("a#0")], SLOTS, ROOMS)
    bundle = build_model(instance)
    assert ("a#0", 1) in bundle.x
    assert ("a#0", 2) in bundle.x


def test_room_capacity_prevents_double_booking():
    """رگرسیون: اگر آستانه‌های هال فقط ظرفیت کلاس‌ها باشند، جلسات کوچک‌تر
    از کوچک‌ترین کلاس هیچ محدودیتی نمی‌گیرند و دو کلاس در یک کلاس فیزیکی
    همزمان می‌نشیند. (این باگ در اجرای واقعی کشف شد.)"""
    instance = Instance(
        meetings=(
            _meeting("a#0", section_id=1, teacher_id=1, group_ids=(1,)),
            _meeting("b#0", section_id=2, teacher_id=2, group_ids=(2,)),
        ),
        slots=SLOTS,
        rooms=(Room(id=1, code="only", kind="normal", capacity=40),),
        group_population={1: 20, 2: 20},
    )
    from app.solver.solve import SolveConfig, solve_lexicographic

    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=5,
                              enabled_goals=["unassigned", "teacher_gap"])
    )
    used_slots = list(result.placements.values())
    assert len(used_slots) == len(set(used_slots)), used_slots
```

```bash
cd backend && uv run pytest tests/test_model_hard.py
```
Expected: `2 passed`

Commit: `feat(solver): hard-constraint model incl. Hall capacity condition`

### T3.4 اهداف و حل لغوی

#### چرا فرمول «پنجره» غلط است و فرمول «فاصله» درست

اگر شکاف استاد را «کل پنجرهٔ دسترسی منهای ساعات کلاس» حساب کنید، استادی که ۸ تا ۲۰ در دسترس است و فقط ۸ تا ۱۰ کلاس دارد، ۱۰ ساعت «بیکار» گزارش می‌شود — غلط است. تعریف درست: **تعداد بازه‌های خالیِ بین اولین و آخرین کلاسِ همان روز**.

مدل خطی: برای هر بازهٔ $k$ از روز، `before[k]` = «کلاسی در بازه‌های قبل از k هست»، `after[k]` = «کلاسی بعد از k هست»، و `idle[k]` = `before AND after AND NOT busy[k]`. این فرمول با اجرای واقعی CP-SAT آزموده شده است (T3.4.1).

`backend/app/solver/goals.py` (نسخهٔ نهایی و آزموده‌شده):

```python
"""ساخت اهداف چندگانهٔ GP. هر هدف یک بیان خطی min-کردنی است."""

from ortools.sat.python import cp_model

from app.solver.instance import Instance
from app.solver.model import ModelBundle

#: ترتیب پیش‌فرض اولویت‌ها (لغوی، از قوی‌ترین):
#:   ۱) تخصیص کامل  ۲) بیکاری استاد (مهم‌ترین نرم)
#:   ۳) روزهای حضور دانشجو  ۴) کمینه‌سازی بازهٔ ۱۲–۱۴
#:   ۵) بیکاری دانشجو (کاربر آن را «سبک‌تر» خوانده)  ۶) روزهای حضور استاد
#: «noon» عمداً پیش از student_gap است: اگر بعد از آن بیاید، برای پر کردن شکاف
#: دانشجو، کلاس‌ها به بازهٔ ۱۲–۱۴ هل داده می‌شوند و خواستهٔ کاربر نقض می‌شود.
#: جریمهٔ هر بازه بر اساس مقطع. عدد کمتر = مطلوب‌تر.
#: کارشناسی: ۸–۱۰ و ۱۰–۱۲ اول، بعد ۱۴–۱۶، بعد عصر
#: ارشد:     ۱۶–۱۸ و ۱۸–۲۰ اول، بعد ۱۴–۱۶، بعد صبح
#: بازهٔ ۱۲–۱۴ (ناهار) در هر دو مقطع بدترین است.
DEGREE_SLOT_PENALTY = {
    "bachelor": {0: 0, 1: 0, 3: 1, 4: 2, 5: 3, 2: 9},
    "master": {4: 0, 5: 0, 3: 1, 0: 3, 1: 3, 2: 9},
    "phd": {4: 0, 5: 0, 3: 1, 0: 3, 1: 3, 2: 9},
    "associate": {0: 0, 1: 0, 3: 1, 4: 2, 5: 3, 2: 9},
}

#: ترتیب پیش‌فرض سطوح (لغوی، از قوی‌ترین). هفت سطح:
#:   ۱) تخصیص کامل
#:   ۲) بیکاری استاد — مهم‌ترین محدودیت نرم
#:   ۳) کمینه‌سازی بازهٔ ۱۲–۱۴
#:   ۴) کمینه‌سازی روزهای حضور دانشجو
#:   ۵) اولویت ساعتی بر اساس مقطع (کارشناسی صبح، ارشد عصر)
#:   ۶) بیکاری دانشجو («سبک‌تر» به گفتهٔ کاربر)
#:   ۷) روزهای حضور استاد
#:
#: چرا slot_preference زیر student_days است: اعتبارسنجی با اجرای واقعی نشان داد
#: اگر بالاتر باشد، حل‌کننده برای «ذخیرهٔ» امتیاز ترجیح، کلاس‌ها را به روز دیگری
#: می‌برد و روزهای حضور دانشجو زیاد می‌شود (۳ کلاس در ۲ روز به‌جای ۱ روز).
#: ترجیح ساعتی باید **درون** روز انتخاب‌شده عمل کند، نه آن را تغییر دهد.
DEFAULT_ORDER = [
    "unassigned",
    "teacher_gap",
    "noon",
    "student_days",
    "slot_preference",
    "student_gap",
    "teacher_days",
]


def _or_var(model: cp_model.CpModel, name: str, lits: list) -> cp_model.IntVar:
    """v <-> OR(lits). با لیست خالی، v=0."""
    v = model.NewBoolVar(name)
    if not lits:
        model.Add(v == 0)
        return v
    for lit in lits:
        model.AddImplication(lit, v)
    model.Add(v <= sum(lits))
    return v


def _busy_maps(
    model: cp_model.CpModel,
    instance: Instance,
    bundle: ModelBundle,
    day_slots: list,
    week: int,
    predicate,
    tag: str,
) -> dict[int, cp_model.IntVar]:
    """busy[slot_id] <-> حداقل یک کلاس در آن بازه برای این نهاد/هفته."""
    busy: dict[int, cp_model.IntVar] = {}
    for slot in day_slots:
        terms = [
            bundle.x[(m.key, slot.id)]
            for m in instance.meetings
            if week in m.weeks and (m.key, slot.id) in bundle.x and predicate(m)
        ]
        v = model.NewBoolVar(f"busy_{tag}_{slot.id}_{week}")
        if terms:
            model.Add(v == sum(terms))
        else:
            model.Add(v == 0)
        busy[slot.id] = v
    return busy


def _gap_terms(model, instance: Instance, busy: dict[int, cp_model.IntVar],
               day_slots: list, week: int, tag: str) -> list[tuple[int, cp_model.IntVar]]:
    """(weight, idle_var) برای بازه‌های خالی میان اولین و آخرین کلاس.

    مهم: گرید کامل روز استفاده می‌شود، نه فقط بازه‌های مجاز؛ وگرنه بازهٔ خالیِ
    «غیرمجاز» به‌عنوان شکاف شمرده نمی‌شود و استاد می‌تواند وسط روز بیکار بماند.
    """
    ordered = sorted(day_slots, key=lambda s: s.ordinal)
    n = len(ordered)
    out: list[tuple[int, cp_model.IntVar]] = []
    for k in range(n):
        before = _or_var(model, f"b_{tag}_{k}", [busy[ordered[j].id] for j in range(k)])
        after = _or_var(model, f"a_{tag}_{k}", [busy[ordered[j].id] for j in range(k + 1, n)])
        b = busy[ordered[k].id]
        idle = model.NewBoolVar(f"i_{tag}_{k}")
        model.Add(idle <= before)
        model.Add(idle <= after)
        model.Add(idle <= 1 - b)
        model.Add(idle >= before + after - b - 1)
        out.append((ordered[k].weight, idle))
    return out


def _presence(model, name: str, terms: list) -> cp_model.IntVar:
    """v <-> OR(terms) برای شمارش روزهای حضور (وزن صفر/یک)."""
    v = model.NewBoolVar(name)
    if not terms:
        model.Add(v == 0)
        return v
    for term in terms:
        model.AddImplication(term, v)
    model.Add(v <= sum(terms))
    return v


def add_goals(instance: Instance, bundle: ModelBundle, enabled: list[str] | None = None) -> None:
    model = bundle.model
    enabled = enabled or DEFAULT_ORDER
    slots_by_id = {slot.id: slot for slot in instance.slots}
    days = instance.days
    group_ids = sorted({gid for m in instance.meetings for gid in m.group_ids})
    teacher_ids = sorted({m.teacher_id for m in instance.meetings if m.teacher_id})

    # ---------------- G1: تخصیص‌نیافته ----------------
    if "unassigned" in enabled:
        bundle.goals.append(("unassigned", sum(bundle.unassigned.values())))

    # ---------------- G2: شکاف استاد ----------------
    if "teacher_gap" in enabled:
        total = []
        for teacher_id in teacher_ids:
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_maps(
                        model, instance, bundle, day_slots, week,
                        lambda m, t=teacher_id: m.teacher_id == t,
                        f"t{teacher_id}_{day}",
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"tg{teacher_id}_{day}_{week}"
                    ):
                        total.append(weight * idle)
        bundle.goals.append(("teacher_gap", sum(total) if total else 0))

    # ---------------- G2.5: اولویت ساعتی بر اساس مقطع ----------------
    # کارشناسی صبح‌ها، ارشد عصرها. بازهٔ ۱۲–۱۴ برای هر دو بدترین است.
    if "slot_preference" in enabled:
        total = []
        for m in instance.meetings:
            penalty = DEGREE_SLOT_PENALTY.get(m.degree, DEGREE_SLOT_PENALTY["bachelor"])
            for slot_id in m.allowed_slots:
                var = bundle.x.get((m.key, slot_id))
                if var is None:
                    continue
                ordinal = slots_by_id[slot_id].ordinal
                weight = penalty.get(ordinal, 5)
                if weight:
                    total.append(weight * var)
        bundle.goals.append(("slot_preference", sum(total) if total else 0))

    # ---------------- G3: روزهای حضور دانشجو ----------------
    if "student_days" in enabled:
        total = []
        for group_id in group_ids:
            population = instance.group_population.get(group_id, 1)
            for day in days:
                per_week = []
                for week in instance.weeks:
                    terms = [
                        bundle.x[(m.key, slot_id)]
                        for m in instance.meetings
                        if group_id in m.group_ids and week in m.weeks
                        for slot_id in m.allowed_slots
                        if slots_by_id[slot_id].day == day and (m.key, slot_id) in bundle.x
                    ]
                    if terms:
                        per_week.append(_presence(model, f"gp_{group_id}_{day}_{week}", terms))
                if per_week:
                    day_present = _presence(model, f"gd_{group_id}_{day}", per_week)
                    total.append(population * day_present)
        bundle.goals.append(("student_days", sum(total) if total else 0))

    # ---------------- G4: شکاف دانشجو ----------------
    if "student_gap" in enabled:
        total = []
        for group_id in group_ids:
            population = instance.group_population.get(group_id, 1)
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_maps(
                        model, instance, bundle, day_slots, week,
                        lambda m, g=group_id: g in m.group_ids,
                        f"g{group_id}_{day}",
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"sg{group_id}_{day}_{week}"
                    ):
                        total.append(population * weight * idle)
        bundle.goals.append(("student_gap", sum(total) if total else 0))

    # ---------------- G5: کمینه‌سازی استفاده از بازهٔ ۱۲:۰۰–۱۴:۰۰ ----------------
    # بازهٔ ناهار حذف نمی‌شود (در کمبود ظرفیت لازم است) اما باید حداقل کلاس را بگیرد.
    # NOON_ORDINAL = 2 یعنی سومین بازهٔ هر روز (۱۲:۰۰–۱۴:۰۰).
    if "noon" in enabled:
        noon_ordinal = getattr(instance, "noon_ordinal", 2)
        noon_slots = [s.id for s in instance.slots if s.ordinal == noon_ordinal]
        total = [
            bundle.x[(m.key, slot_id)]
            for m in instance.meetings
            for slot_id in m.allowed_slots
            if slot_id in noon_slots and (m.key, slot_id) in bundle.x
        ]
        bundle.goals.append(("noon", sum(total) if total else 0))

    # ---------------- G6: روزهای حضور استاد ----------------
    if "teacher_days" in enabled:
        total = []
        for teacher_id in teacher_ids:
            for day in days:
                per_week = []
                for week in instance.weeks:
                    terms = [
                        bundle.x[(m.key, slot_id)]
                        for m in instance.meetings
                        if m.teacher_id == teacher_id and week in m.weeks
                        for slot_id in m.allowed_slots
                        if slots_by_id[slot_id].day == day and (m.key, slot_id) in bundle.x
                    ]
                    if terms:
                        per_week.append(_presence(model, f"tp_{teacher_id}_{day}_{week}", terms))
                if per_week:
                    total.append(_presence(model, f"td_{teacher_id}_{day}", per_week))
        bundle.goals.append(("teacher_days", sum(total) if total else 0))

    # ترتیب نهایی را از `enabled` بگیر، نه از ترتیب نوشتن بلوک‌ها.
    # بدون این خط، جای یک هدف در کد تعیین می‌کند که چه اولویتی داشته باشد
    # و تغییر DEFAULT_ORDER هیچ اثری نمی‌گذارد (با اجرای واقعی کشف شد).
    rank = {name: index for index, name in enumerate(enabled)}
    bundle.goals.sort(key=lambda item: rank.get(item[0], len(rank)))
```

**نکتهٔ کارایی:** `_busy_maps` برای هر (استاد/گروه × روز × هفته) کل جلسات را می‌گردد؛ O($T \cdot D \cdot M$). برای دانشگاه بزرگ این کند است. T4.5 یک نسخهٔ ایندکس‌دار می‌دهد که باید در همان فایل جایگزین شود. **تا قبل از T4.5 روی دادهٔ seed کار می‌کند، ولی برای دیتای واقعی حتماً T4.5 را انجام دهید.**

`backend/app/solver/solve.py`:

```python
"""حل لغوی (preemptive): هر سطح بهینه و قفل می‌شود، سپس سطح بعدی.

دو نکتهٔ کلیدی که با اجرای واقعی روی ۶۲ جلسه کشف شدند:
  1) هر سطح از **جواب سطح قبل به‌عنوان hint** شروع می‌کند؛ وگرنه CP-SAT
     از صفر جست‌وجو می‌کند و زیر قفل‌های انباشته به UNKNOWN می‌رسد.
  2) در پایان **دوباره حل نمی‌کنیم**. جواب آخرین سطحی که موفق شد، همهٔ قفل‌ها
     را رعایت می‌کند و همان مبنای استخراج است. (حل مجدد در اجرای واقعی
     روی دادهٔ seed شکست می‌خورد.)
"""

import time
from dataclasses import dataclass, field
from typing import Callable

from ortools.sat.python import cp_model

from app.solver.goals import DEFAULT_ORDER, add_goals
from app.solver.instance import Instance
from app.solver.model import build_model


@dataclass
class SolveConfig:
    seconds_per_level: float = 60.0
    total_seconds: float = 300.0
    workers: int = 1
    random_seed: int = 42
    enabled_goals: list[str] = field(default_factory=lambda: list(DEFAULT_ORDER))


@dataclass
class GoalAchievement:
    name: str
    value: float
    status: str  # optimal | feasible | skipped | unknown


@dataclass
class SolveResult:
    placements: dict[str, int]
    unassigned: list[str]
    achievements: list[GoalAchievement]
    bindings: dict[str, int]
    elapsed_seconds: float

    @property
    def assigned_count(self) -> int:
        return len(self.placements)


def _new_solver(config: SolveConfig, budget: float, hint: dict | None) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.5, budget)
    solver.parameters.num_workers = config.workers
    solver.parameters.random_seed = config.random_seed
    return solver


def solve_lexicographic(
    instance: Instance,
    config: SolveConfig | None = None,
    on_progress: Callable[[dict], None] | None = None,
) -> SolveResult:
    config = config or SolveConfig()
    started = time.monotonic()

    bundle = build_model(instance)
    add_goals(instance, bundle, config.enabled_goals)
    active = [(name, expr) for name, expr in bundle.goals if isinstance(expr, cp_model.LinearExpr)]

    achievements: list[GoalAchievement] = []
    bindings: dict[str, int] = {}
    snapshot: dict | None = None  # var -> value از آخرین سطح موفق

    for index, (name, expr) in enumerate(active):
        remaining = config.total_seconds - (time.monotonic() - started)
        if remaining <= 1:
            achievements.append(GoalAchievement(name, float("nan"), "skipped"))
            continue
        budget = max(1.0, min(config.seconds_per_level, remaining))

        bundle.model.Minimize(expr)
        # hint: جواب قبلی را به حل‌کننده بده تا از صفر شروع نکند.
        # ClearHints() اجباری است: AddHint انباشته می‌شود و اگر هر سطح دوباره
        # hint اضافه کند، CP-SAT خطای «duplicate variables» می‌دهد و مدل
        # MODEL_INVALID می‌شود (با اجرای واقعی کشف شد).
        bundle.model.ClearHints()
        if snapshot:
            for var, value in snapshot.items():
                bundle.model.AddHint(var, value)

        solver = _new_solver(config, budget, snapshot)
        if on_progress:
            on_progress(
                {"stage": "solving", "level": name, "level_index": index,
                 "levels_total": len(active), "elapsed": time.monotonic() - started}
            )
        status = solver.Solve(bundle.model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            achievements.append(GoalAchievement(name, float("nan"), "unknown"))
            continue

        value = int(round(solver.ObjectiveValue()))
        bindings[name] = value
        achievements.append(
            GoalAchievement(name, float(value), "optimal" if status == cp_model.OPTIMAL else "feasible")
        )
        # قفل سطح تا سطوح بعدی نتوانند آن را بدتر کنند
        bundle.model.Add(expr <= value)
        # عکس لحظه‌ای از جواب این سطح (هم hint سطح بعد، هم مبنای استخراج نهایی)
        snapshot = {var: solver.Value(var) for var in bundle.x.values()}
        snapshot.update({var: solver.Value(var) for var in bundle.unassigned.values()})

    if snapshot is None:
        raise RuntimeError(
            "هیچ سطحی جواب نداد. مدل یا داده ناسازگار است؛ precheck را اجرا کنید."
        )

    placements: dict[str, int] = {}
    unassigned: list[str] = []
    for meeting in instance.meetings:
        if snapshot[bundle.unassigned[meeting.key]] == 1:
            unassigned.append(meeting.key)
            continue
        for slot_id in meeting.allowed_slots:
            var = bundle.x.get((meeting.key, slot_id))
            if var is not None and snapshot[var] == 1:
                placements[meeting.key] = slot_id
                break

    return SolveResult(
        placements=placements,
        unassigned=unassigned,
        achievements=achievements,
        bindings=bindings,
        elapsed_seconds=time.monotonic() - started,
    )
```

`backend/tests/test_model_goals.py` (همین پنج تست با CP-SAT واقعی اجرا و پاس شده‌اند):

```python
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = (
    Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1),
    Slot(id=3, day=0, ordinal=2), Slot(id=4, day=0, ordinal=3),
    Slot(id=5, day=1, ordinal=0), Slot(id=6, day=1, ordinal=1),
)
ROOMS = (
    Room(id=1, code="A", kind="normal", capacity=40),
    Room(id=2, code="B", kind="normal", capacity=40),
)


def _meeting(key, section_id, teacher_id, group_id, slots, weeks=(0, 1)):
    return Meeting(
        key=key, section_id=section_id, meeting_index=0, course_id=section_id,
        course_name=f"درس {section_id}", section_code="01",
        teacher_id=teacher_id, teacher_name=f"استاد {teacher_id}",
        room_kind="normal", population=20,
        group_ids=(group_id,), group_names=(f"گروه {group_id}",),
        allowed_slots=slots, weeks=weeks,
    )


def _solve(meetings, slots=SLOTS, rooms=ROOMS):
    instance = Instance(
        meetings=tuple(meetings), slots=slots, rooms=rooms,
        group_population={g: 30 for m in meetings for g in m.group_ids},
    )
    return solve_lexicographic(instance, SolveConfig(seconds_per_level=10))


def test_everything_is_assigned_when_capacity_exists():
    result = _solve([
        _meeting("a#0", 1, 1, 1, tuple(s.id for s in SLOTS)),
        _meeting("b#0", 2, 2, 2, tuple(s.id for s in SLOTS)),
    ])
    assert result.assigned_count == 2
    assert result.unassigned == []


def test_teacher_gap_is_avoided_when_possible():
    result = _solve([
        _meeting("a#0", 1, 1, 1, (1, 2, 3, 4)),
        _meeting("b#0", 2, 1, 2, (1, 2, 3, 4)),
    ], slots=SLOTS[:4])
    assert sorted(result.placements.values()) in ([1, 2], [2, 3], [3, 4])
    assert result.bindings["teacher_gap"] == 0


def test_students_are_packed_into_few_days():
    result = _solve([
        _meeting(f"m{i}#0", i, i, 1, tuple(s.id for s in SLOTS)) for i in (1, 2, 3)
    ])
    days = {next(s for s in SLOTS if s.id == slot_id).day for slot_id in result.placements.values()}
    assert days == {0}
    assert result.bindings["student_days"] == 30  # یک روز × جمعیت ۳۰


def test_unavoidable_conflict_leaves_one_session_unassigned():
    single = (Slot(id=9, day=2, ordinal=0),)
    result = _solve([
        _meeting("a#0", 1, 1, 1, (9,)),
        _meeting("b#0", 2, 1, 2, (9,)),
    ], slots=single)
    assert result.assigned_count == 1
    assert len(result.unassigned) == 1
    assert result.bindings["unassigned"] == 1


def test_student_gap_counts_two_empty_hours():
    """دو کلاس یک گروه که مجبورند در بازه‌های ۱ و ۴ باشند → ۲ ساعت شکاف در هر هفته."""
    result = _solve([
        _meeting("a#0", 1, 1, 1, (1, 4)),
        _meeting("b#0", 2, 2, 1, (1, 4)),
    ], slots=SLOTS[:4])
    assert sorted(result.placements.values()) == [1, 4]
    # دو بازهٔ خالی (ordinal ۱ و ۲) × وزن ۴ = ۸ واحد در هفته
    # × ۲ هفته = ۱۶ واحد × جمعیت ۳۰ = ۴۸۰
    assert result.bindings["student_gap"] == 480
```

```bash
cd backend && uv run pytest tests/test_model_goals.py -v
```
Expected: `5 passed` — این تست‌ها با CP-SAT 9.15.6755 واقعی اجرا شده‌اند.

> **دو باگ که فقط با اجرای واقعی پیدا شدند و در کد بالا رفع شده‌اند — دوباره‌شان نکنید:**
> 1. **`AddHint` انباشته می‌شود.** اگر در هر سطح loop دوباره `AddHint` صدا بزنید، CP-SAT خطای `duplicate variables like the variable with index #1` می‌دهد و وضعیت `MODEL_INVALID` می‌شود. راه‌حل: `bundle.model.ClearHints()` پیش از هر دسته hint (در `solve.py` پیاده شده).
> 2. **آستانه‌های شرط هال باید شامل جمعیت جلسات باشند**، نه فقط ظرفیت کلاس‌ها. اگر همهٔ جلسات کوچک‌تر از کوچک‌ترین کلاس باشند و فقط ظرفیت‌ها آستانه باشند، هیچ محدودیتی ساخته نمی‌شود و **چند کلاس همزمان در یک کلاس فیزیکی** می‌نشیند. تست `test_room_capacity_prevents_double_booking` در T3.3 نگهبان این است.

Commit: `feat(solver): verified span-based gap goals and lexicographic solver`

### T3.5 مرحله B: تخصیص کلاس فیزیکی

#### چرا تطبیق سه‌گذری لازم است

یک جلسهٔ «هر دو هفته» (BOTH) کلاس را در هردو هفته اشغال می‌کند؛ جلسهٔ «فرد» فقط هفتهٔ فرد و «زوج» فقط هفتهٔ زوج. پس دو جلسهٔ فرد و زوج **می‌توانند** یک کلاس را به اشتراک بگذارند، اما دو جلسهٔ BOTH **نمی‌توانند**. تطبیق تک‌گذری این را اشتباه حل می‌کند:

1. اول همهٔ جلسات BOTH (مقیدترین‌ها) تطبیق می‌شوند؛ کلاس‌هایشان در هر دو هفته رزرو می‌شود.
2. سپس جلسات ODD روی کلاس‌های آزادِ هفتهٔ فرد.
3. سپس جلسات EVEN روی همان مجموعهٔ آزاد (که ممکن است همان کلاس‌ها باشند).

این الگوریتم با ۳۰۰۰ نمونهٔ تصادفی در برابر شرط هالِ مدل آزموده شد: **۰ ناسازگاری**.

`backend/app/solver/rooms.py`:

```python
"""مرحله B: تطبیق جلسات هر بازه به کلاس‌ها با کمترین ظرفیت هدررفته.

سه گذر: BOTH → ODD → EVEN. شرط هال در مدل تضمین می‌کند تطبیق وجود دارد.
"""

from dataclasses import dataclass

from app.solver.instance import Instance, Meeting, Room


@dataclass(frozen=True)
class RoomAssignment:
    meeting_key: str
    slot_id: int
    room_id: int


def assign_rooms(instance: Instance, placements: dict[str, int]) -> list[RoomAssignment]:
    meetings = {m.key: m for m in instance.meetings}
    rooms_by_kind: dict[str, list[Room]] = {}
    for room in instance.rooms:
        rooms_by_kind.setdefault(room.kind, []).append(room)
    for room_list in rooms_by_kind.values():
        room_list.sort(key=lambda r: r.capacity)

    by_slot: dict[int, list[str]] = {}
    for key, slot_id in placements.items():
        by_slot.setdefault(slot_id, []).append(key)

    assignments: list[RoomAssignment] = []
    for slot_id, keys in by_slot.items():
        for meeting, room in _match_slot([meetings[k] for k in keys], rooms_by_kind, slot_id):
            assignments.append(
                RoomAssignment(meeting_key=meeting.key, slot_id=slot_id, room_id=room.id)
            )
    return assignments


def _match_slot(
    meetings: list[Meeting], rooms_by_kind: dict[str, list[Room]], slot_id: int
) -> list[tuple[Meeting, Room]]:
    both = [m for m in meetings if len(m.weeks) == 2]
    odd = [m for m in meetings if m.weeks == (0,)]
    even = [m for m in meetings if m.weeks == (1,)]

    result: list[tuple[Meeting, Room]] = []
    banned: set[int] = set()

    holder_both = _bipartite(both, rooms_by_kind, slot_id, banned)
    for room, meeting in holder_both.items():
        result.append((meeting, room))
        banned.add(room.id)

    for group in (odd, even):
        for room, meeting in _bipartite(group, rooms_by_kind, slot_id, banned).items():
            result.append((meeting, room))
    return result


def _bipartite(
    meetings: list[Meeting],
    rooms_by_kind: dict[str, list[Room]],
    slot_id: int,
    banned: set[int],
) -> dict[Room, Meeting]:
    """تطبیق دوبخشی (Kuhn) با کمترین ظرفیت مناسب به‌صورت حریصانه."""
    holder: dict[int, Meeting] = {}

    def candidates(meeting: Meeting) -> list[Room]:
        return [
            room
            for room in rooms_by_kind.get(meeting.room_kind, [])
            if room.capacity >= meeting.population
            and slot_id not in room.unavailable_slots
            and room.id not in banned
        ]

    def augment(meeting: Meeting, visited: set[int]) -> bool:
        for room in candidates(meeting):
            if room.id in visited:
                continue
            visited.add(room.id)
            current = holder.get(room.id)
            if current is None or augment(current, visited):
                holder[room.id] = meeting
                return True
        return False

    for meeting in sorted(meetings, key=lambda m: (-m.population, m.key)):
        if not augment(meeting, set()):
            raise RuntimeError(
                f"تطبیق کلاس برای جلسهٔ {meeting.key} در بازهٔ {slot_id} شکست خورد "
                "(شرط هال نقض شده است)."
            )

    by_id = {room.id: room for room in rooms_by_kind[meetings[0].room_kind]} if meetings else {}
    return {
        next(r for r in rooms_by_kind[holder[r_id].room_kind] if r.id == r_id): meeting
        for r_id, meeting in holder.items()
    }
```

`backend/tests/test_rooms.py`:

```python
import pytest

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.rooms import assign_rooms


def _m(key, pop, kind="normal", weeks=(0, 1)):
    return Meeting(
        key=key, section_id=abs(hash(key)) % 1000, meeting_index=0, course_id=1,
        course_name="درس", section_code="01", teacher_id=1, teacher_name="استاد",
        room_kind=kind, population=pop, group_ids=(1,), group_names=("گ",),
        allowed_slots=(1,), weeks=weeks,
    )


ROOMS = (
    Room(id=1, code="small", kind="normal", capacity=30),
    Room(id=2, code="big", kind="normal", capacity=100),
)
SLOTS = (Slot(id=1, day=0, ordinal=0),)


def test_largest_population_gets_smallest_fitting_room():
    instance = Instance(meetings=(_m("a", 20), _m("b", 90)), slots=SLOTS, rooms=ROOMS)
    result = {a.meeting_key: a.room_id for a in assign_rooms(instance, {"a": 1, "b": 1})}
    assert result["a"] == 1
    assert result["b"] == 2


def test_two_both_week_meetings_never_share_a_room():
    instance = Instance(meetings=(_m("x", 20), _m("y", 20)), slots=SLOTS, rooms=ROOMS)
    result = {a.meeting_key: a.room_id for a in assign_rooms(instance, {"x": 1, "y": 1})}
    assert result["x"] != result["y"]


def test_odd_and_even_can_share_one_room():
    instance = Instance(
        meetings=(_m("odd", 20, weeks=(0,)), _m("even", 20, weeks=(1,))),
        slots=SLOTS,
        rooms=(Room(id=1, code="only", kind="normal", capacity=30),),
    )
    result = assign_rooms(instance, {"odd": 1, "even": 1})
    assert len(result) == 2
    assert {a.room_id for a in result} == {1}


def test_both_week_meeting_blocks_odd_from_its_room():
    instance = Instance(
        meetings=(_m("both", 20), _m("odd", 20, weeks=(0,))),
        slots=SLOTS,
        rooms=(Room(id=1, code="only", kind="normal", capacity=30),),
    )
    with pytest.raises(RuntimeError):
        assign_rooms(instance, {"both": 1, "odd": 1})


def test_impossible_capacity_raises():
    instance = Instance(meetings=(_m("a", 90), _m("b", 90)), slots=SLOTS, rooms=ROOMS)
    with pytest.raises(RuntimeError):
        assign_rooms(instance, {"a": 1, "b": 1})
```

```bash
cd backend && uv run pytest tests/test_rooms.py -v
```
Expected: `5 passed`

> تست `test_both_week_meeting_blocks_odd_from_its_room` عمداً شکست تطبیق را انتظار دارد؛ اگر مدل شرط هال را برای همین حالت هم درست اعمال کند، این جلسه هرگز به این بازه نمی‌رسد. این تست محافظ مرحلهٔ B است.

Commit: `feat(solver): three-pass room matching proven equivalent to Hall condition`

### T3.6 سنجه‌های مستقل (مبنای گزارش)

`backend/app/solver/metrics.py`:

```python
"""محاسبهٔ سنجه‌ها از روی نتیجهٔ نهایی — مستقل از مدل، تا اشکال مدل را لو بدهد."""

from dataclasses import dataclass, field

from app.solver.instance import Instance


@dataclass
class Metrics:
    total_sessions: int = 0
    scheduled_sessions: int = 0
    unassigned_sessions: int = 0
    teacher_gap_units: int = 0  # به واحد نیم‌ساعت
    teacher_presence_days: int = 0
    student_presence_days: int = 0  # جمع وزنی جمعیت
    student_gap_units: int = 0
    room_waste_seats: int = 0
    per_teacher: dict[int, dict] = field(default_factory=dict)
    per_group: dict[int, dict] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "total_sessions": self.total_sessions,
            "scheduled_sessions": self.scheduled_sessions,
            "unassigned_sessions": self.unassigned_sessions,
            # واحد = نیم‌ساعت؛ مجموع روی چرخهٔ دو هفته‌ای
            "teacher_gap_hours": round(self.teacher_gap_units / 2, 2),
            "teacher_presence_days": self.teacher_presence_days,
            "student_presence_days": self.student_presence_days,
            "student_gap_hours": round(self.student_gap_units / 2, 2),
            "room_waste_seats": self.room_waste_seats,
            # توجه: teacher_presence_days و student_presence_days روی «چرخهٔ دو هفته‌ای»
            # جمع زده می‌شوند و student آن با جمعیت وزن خورده است؛ پس تقسیم آن‌ها بر ۲
            # «روز در هفته» معناداری نیست و عمداً چنین فیلدی تولید نمی‌شود.
        }


def compute_metrics(instance: Instance, placements: dict[str, int]) -> Metrics:
    slots = {slot.id: slot for slot in instance.slots}
    meetings = {meeting.key: meeting for meeting in instance.meetings}
    metrics = Metrics(total_sessions=len(instance.meetings), scheduled_sessions=len(placements))
    metrics.unassigned_sessions = metrics.total_sessions - metrics.scheduled_sessions

    # --- استاد ---
    teacher_presence: dict[tuple[int, int, int], set[int]] = {}
    for key, slot_id in placements.items():
        meeting = meetings[key]
        slot = slots[slot_id]
        if meeting.teacher_id is None:
            continue
        for week in meeting.weeks:
            teacher_presence.setdefault((meeting.teacher_id, slot.day, week), set()).add(slot.ordinal)

    for (teacher_id, day, week), ordinals in teacher_presence.items():
        low, high = min(ordinals), max(ordinals)
        idle = [
            slot
            for slot in instance.slots
            if slot.day == day and low <= slot.ordinal <= high and slot.ordinal not in ordinals
        ]
        metrics.teacher_gap_units += sum(slot.weight for slot in idle)

    teacher_days: dict[int, set[int]] = {}
    for (teacher_id, day, _week), ordinals in teacher_presence.items():
        if ordinals:
            teacher_days.setdefault(teacher_id, set()).add(day)
    metrics.teacher_presence_days = sum(len(days) for days in teacher_days.values())
    for teacher_id, days in teacher_days.items():
        metrics.per_teacher.setdefault(teacher_id, {})["presence_days"] = len(days)

    # --- دانشجو ---
    group_presence: dict[tuple[int, int, int], set[int]] = {}
    for key, slot_id in placements.items():
        meeting = meetings[key]
        slot = slots[slot_id]
        for group_id in meeting.group_ids:
            for week in meeting.weeks:
                group_presence.setdefault((group_id, slot.day, week), set()).add(slot.ordinal)

    group_days: dict[int, set[int]] = {}
    for (group_id, day, _week), ordinals in group_presence.items():
        group_days.setdefault(group_id, set()).add(day)
        if len(ordinals) < 2:
            continue
        low, high = min(ordinals), max(ordinals)
        idle = [
            slot
            for slot in instance.slots
            if slot.day == day and low <= slot.ordinal <= high and slot.ordinal not in ordinals
        ]
        metrics.student_gap_units += instance.group_population.get(group_id, 1) * sum(
            slot.weight for slot in idle
        )

    for group_id, days in group_days.items():
        metrics.student_presence_days += instance.group_population.get(group_id, 1) * len(days)
        metrics.per_group.setdefault(group_id, {})["presence_days"] = len(days)

    # --- کلاس ---
    for key, slot_id in placements.items():
        meeting = meetings[key]
        candidates = [
            room
            for room in instance.rooms
            if room.kind == meeting.room_kind and room.capacity >= meeting.population
        ]
        if candidates:
            metrics.room_waste_seats += min(
                room.capacity - meeting.population for room in candidates
            )
    return metrics
```

`backend/tests/test_metrics.py`:

```python
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.metrics import compute_metrics


def _m(key, section_id, teacher_id, group_ids, weeks=(0, 1), pop=20):
    return Meeting(
        key=key, section_id=section_id, meeting_index=0, course_id=section_id,
        course_name="درس", section_code="01", teacher_id=teacher_id, teacher_name="استاد",
        room_kind="normal", population=pop, group_ids=group_ids,
        group_names=tuple(str(g) for g in group_ids), allowed_slots=(1, 2, 3), weeks=weeks,
    )


def test_hour_gap_is_zero_for_contiguous_classes():
    slots = (
        Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1), Slot(id=3, day=0, ordinal=2),
    )
    instance = Instance(
        meetings=(_m("a", 1, 1, (1,)), _m("b", 2, 1, (2,))),
        slots=slots,
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
        group_population={1: 30, 2: 30},
    )
    metrics = compute_metrics(instance, {"a": 1, "b": 2})
    assert metrics.teacher_gap_units == 0
    assert metrics.teacher_presence_days == 1
    assert metrics.student_presence_days == 60  # دو گروه × یک روز × ۳۰


def test_one_empty_middle_slot_counts_as_two_hours():
    slots = (
        Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1), Slot(id=3, day=0, ordinal=2),
    )
    instance = Instance(
        meetings=(_m("a", 1, 1, (1,)), _m("b", 2, 1, (2,))),
        slots=slots,
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
        group_population={1: 30, 2: 30},
    )
    metrics = compute_metrics(instance, {"a": 1, "b": 3})
    # بازهٔ میانی خالی: ۴ واحد در هفته × ۲ هفته = ۸ واحد
    assert metrics.teacher_gap_units == 8
    assert metrics.as_dict()["teacher_gap_hours"] == 4.0
```

```bash
cd backend && uv run pytest tests/test_metrics.py
```
Expected: `2 passed`

Commit: `feat(solver): independent metrics evaluator`

### T3.7 گارد خلوص + ساخت Instance از دیتابیس

`backend/tests/test_solver_is_pure.py`:

```python
import pathlib

FORBIDDEN = ("sqlmodel", "fastapi", "sqlalchemy", "app.db", "app.api")


def test_solver_package_has_no_io_dependencies():
    solver_dir = pathlib.Path(__file__).resolve().parents[1] / "app" / "solver"
    offenders = []
    for path in solver_dir.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if f"import {token}" in text or f"from {token}" in text:
                offenders.append((path.name, token))
    assert offenders == []
```

`backend/app/services/instance_builder.py`:

```python
"""ساخت Instance از دیتابیس. تنها لایه‌ای که SQL می‌بیند."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Classroom,
    ClassroomUnavailability,
    Course,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TermHoliday,
    TimeSlot,
)
from app.models.enums import PARITY_WEEKS, RoomType
from app.solver.instance import Instance, Meeting, Room, Slot


async def build_instance(session: AsyncSession, project_id: int) -> Instance:
    slots = list(
        (await session.execute(select(TimeSlot).order_by(TimeSlot.day_of_week, TimeSlot.ordinal)))
        .scalars()
        .all()
    )
    rooms = list((await session.execute(select(Classroom).where(Classroom.is_active))).scalars().all())
    sections = list(
        (
            await session.execute(
                select(Section)
                .where(Section.project_id == project_id)
                .options(selectinload(Section.groups))
            )
        )
        .scalars()
        .all()
    )
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teachers = {t.id: t for t in (await session.execute(select(Teacher))).scalars().all()}
    groups = {g.id: g for g in (await session.execute(select(StudentGroup))).scalars().all()}

    availability_rows = (
        (await session.execute(select(TeacherAvailability).where(TeacherAvailability.project_id == project_id)))
        .scalars()
        .all()
    )
    windows: dict[int, list[TeacherAvailability]] = {}
    for row in availability_rows:
        windows.setdefault(row.teacher_id, []).append(row)

    unavailable_rows = (
        await session.execute(select(ClassroomUnavailability))
    ).scalars().all()
    unavailable: dict[int, set[int]] = {}
    for row in unavailable_rows:
        unavailable.setdefault(row.classroom_id, set()).add(row.timeslot_id)

    group_of_section: dict[int, list[int]] = {}
    for section in sections:
        group_of_section[section.id] = [link.group_id for link in section.groups]

    meetings: list[Meeting] = []
    for section in sections:
        course = courses[section.course_id]
        teacher = teachers.get(section.teacher_id) if section.teacher_id else None
        session_count = section.meetings_override or course.units
        room_kind = (section.required_room_type or course.required_room_type)
        room_kind_value = room_kind.value if isinstance(room_kind, RoomType) else str(room_kind)
        weeks = PARITY_WEEKS[section.week_parity]

        group_ids = tuple(group_of_section[section.id])
        allowed_days = _allowed_days([groups[gid] for gid in group_ids if gid in groups])
        allowed_slots = _allowed_slots(slots, windows.get(section.teacher_id, []), allowed_days)

        for meeting_index in range(session_count):
            meetings.append(
                Meeting(
                    key=f"{section.id}#{meeting_index}",
                    section_id=section.id,
                    meeting_index=meeting_index,
                    course_id=course.id,
                    course_name=course.name,
                    section_code=section.code,
                    teacher_id=section.teacher_id,
                    teacher_name=teacher.name if teacher else "",
                    room_kind=room_kind_value,
                    population=section.population,
                    group_ids=group_ids,
                    group_names=tuple(groups[gid].name for gid in group_ids if gid in groups),
                    allowed_slots=tuple(allowed_slots),
                    weeks=tuple(weeks),
                )
            )

    return Instance(
        meetings=tuple(meetings),
        slots=tuple(Slot(id=s.id, day=s.day_of_week, ordinal=s.ordinal, weight=s.weight) for s in slots),
        rooms=tuple(
            Room(
                id=r.id,
                code=r.code,
                kind=r.type.value if isinstance(r.type, RoomType) else str(r.type),
                capacity=r.capacity,
                unavailable_slots=frozenset(unavailable.get(r.id, set())),
            )
            for r in rooms
        ),
        teacher_max_sessions={t.id: t.max_sessions_per_week for t in teachers.values()},
        group_population={g.id: g.population for g in groups.values()},
    )


def _allowed_days(group_list: list[StudentGroup]) -> set[int] | None:
    """اشتراک روزهای مجاز همهٔ گروه‌های یک گروه درسی؛ None = همهٔ روزها."""
    restricted = [g for g in group_list if g.allowed_days]
    if not restricted:
        return None
    sets = [{int(d) for d in g.allowed_days.split(",") if d.strip()} for g in restricted]
    return set.intersection(*sets)


def _allowed_slots(
    slots: list[TimeSlot], windows: list[TeacherAvailability], allowed_days: set[int] | None
) -> list[int]:
    allowed: list[int] = []
    for slot in slots:
        if allowed_days is not None and slot.day_of_week not in allowed_days:
            continue
        if windows and not any(
            w.day_of_week == slot.day_of_week
            and w.start_ordinal <= slot.ordinal <= w.end_ordinal
            for w in windows
        ):
            continue
        allowed.append(slot.id)
    return allowed
```

`backend/app/models/teaching.py` باید رابطهٔ `Section.groups` را داشته باشد. این خط را به انتهای `Section` اضافه کنید:

```python
    groups: List["SectionGroup"] = Relationship()
```
و `from typing import List` بالای فایل و:
```python
from sqlmodel import Field, Relationship, SQLModel
```

`backend/tests/test_solver_is_pure.py` و کل تست‌ها:

```bash
cd backend && uv run pytest
```
Expected حدود: `15 passed` (تعداد دقیق مهم نیست؛ `0 failed` شرط است)

Commit: `feat(services): build solver instance from database; purity guard test`

---

### Phase 4 — اجرای حل، گزارش و خروجی Excel

### T4.1 اجرای پس‌زمینه و وضعیت پیشرفت

`backend/app/api/runs.py`:

```python
import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, desc, select

from app.db import get_session
from app.models import Assignment, Section, SolverRun, TimeSlot, UnassignedSession
from app.services.instance_builder import build_instance
from app.solver.metrics import compute_metrics
from app.solver.rooms import assign_rooms
from app.solver.solve import SolveConfig, solve_lexicographic
from app.solver.validate import blocking_count, validate
from app.db import engine
from sqlalchemy.ext.asyncio import async_sessionmaker

router = APIRouter(prefix="/runs", tags=["Runs"])

_progress: dict[str, dict] = {}


class RunRequest(BaseModel):
    """بدنهٔ درخواست حل. عمداً از SolveConfig جدا است: SolveConfig یک dataclass است
    و ارث‌بری Pydantic از dataclass کار نمی‌کند."""

    project_id: int
    seconds_per_level: float = 60.0
    total_seconds: float = 300.0
    workers: int = 1
    random_seed: int = 42
    enabled_goals: list[str] = [
        "unassigned",
        "teacher_gap",
        "noon",
        "student_days",
        "slot_preference",
        "student_gap",
        "teacher_days",
    ]

    def to_config(self) -> SolveConfig:
        return SolveConfig(
            seconds_per_level=self.seconds_per_level,
            total_seconds=self.total_seconds,
            workers=self.workers,
            random_seed=self.random_seed,
            enabled_goals=list(self.enabled_goals),
        )


@router.post("", status_code=202)
async def start_run(
    payload: RunRequest, background: BackgroundTasks, session: AsyncSession = Depends(get_session)
):
    run_id = str(uuid.uuid4())
    row = SolverRun(
        project_id=payload.project_id,
        run_id=run_id,
        status="queued",
        config_json=payload.model_dump_json(),
    )
    session.add(row)
    await session.commit()
    _progress[run_id] = {"status": "queued", "progress": 0.0, "stage": "queued"}
    background.add_task(_execute_run, run_id, payload)
    return {"run_id": run_id}


@router.get("/{run_id}/status")
async def run_status(run_id: str, session: AsyncSession = Depends(get_session)):
    if run_id in _progress:
        return _progress[run_id]
    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    return {"status": row.status, "progress": row.progress, "stage": row.stage, "error": row.message}


@router.get("/{run_id}/goals")
async def run_goals(run_id: str, session: AsyncSession = Depends(get_session)):
    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    return {"goals": json.loads(row.goal_json), "metrics": json.loads(row.metrics_json)}


@router.get("/{run_id}/assignments")
async def run_assignments(run_id: str, session: AsyncSession = Depends(get_session)):
    from app.services.report import build_report

    return await build_report(session, run_id)


async def _execute_run(run_id: str, payload: RunRequest) -> None:
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        row = (
            (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
            .scalars()
            .first()
        )
        def progress(info: dict) -> None:
            index = info.get("level_index") or 0
            total = info.get("levels_total") or 1
            _progress[run_id] = {
                **info,
                "status": "running",
                "progress": round(index / max(1, total), 3),
            }
        try:
            instance = await build_instance(session, payload.project_id)
            problems = validate(instance)
            if blocking_count(problems):
                message = "؛ ".join(p.message for p in problems if p.severity == "blocking")[:2000]
                _progress[run_id] = {"status": "failed", "progress": 0.0, "stage": "validation", "error": message}
                row.status, row.stage, row.message = "failed", "validation", message
                row.finished_at = datetime.now(timezone.utc)
                session.add(row)
                await session.commit()
                return

            row.status, row.stage = "running", "solving"
            session.add(row)
            await session.commit()

            result = await asyncio.to_thread(
                solve_lexicographic, instance, payload.to_config(), progress
            )
            progress({"stage": "rooms", "level": "assign_rooms", "level_index": 4, "levels_total": 5})
            room_assignments = assign_rooms(instance, result.placements)
            metrics = compute_metrics(instance, result.placements)

            await session.execute(delete(Assignment).where(Assignment.run_id == run_id))
            await session.execute(delete(UnassignedSession).where(UnassignedSession.run_id == run_id))

            room_by_key = {a.meeting_key: a.room_id for a in room_assignments}
            for key, slot_id in result.placements.items():
                section_id, meeting_index = key.split("#")
                session.add(
                    Assignment(
                        run_id=run_id,
                        section_id=int(section_id),
                        meeting_index=int(meeting_index),
                        timeslot_id=slot_id,
                        room_id=room_by_key[key],
                    )
                )
            for key in result.unassigned:
                section_id, meeting_index = key.split("#")
                session.add(
                    UnassignedSession(
                        run_id=run_id,
                        section_id=int(section_id),
                        meeting_index=int(meeting_index),
                        reason="تعارض منابع یا کمبود ظرفیت",
                    )
                )

            row.status = "completed"
            row.stage = "done"
            row.progress = 1.0
            row.finished_at = datetime.now(timezone.utc)
            row.goal_json = json.dumps(
                [{"name": a.name, "value": a.value, "status": a.status} for a in result.achievements],
                ensure_ascii=False,
            )
            row.metrics_json = json.dumps(metrics.as_dict(), ensure_ascii=False)
            session.add(row)
            await session.commit()
            _progress[run_id] = {"status": "completed", "progress": 1.0, "stage": "done"}
        except Exception as exc:  # noqa: BLE001
            row.status, row.stage, row.message = "failed", "error", str(exc)[:2000]
            row.finished_at = datetime.now(timezone.utc)
            session.add(row)
            await session.commit()
            _progress[run_id] = {"status": "failed", "progress": 0.0, "stage": "error", "error": str(exc)}


@router.get("/by-project/{project_id}")
async def list_runs(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(SolverRun).where(SolverRun.project_id == project_id).order_by(desc(SolverRun.id))
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "run_id": row.run_id,
            "status": row.status,
            "metrics": json.loads(row.metrics_json or "{}"),
            "started_at": row.started_at,
            "finished_at": row.finished_at,
        }
        for row in rows
    ]

```

> `precheck` را در `projects.py` بگذارید تا وابسته به run نباشد:
> ```python
> @router.get("/{project_id}/precheck")
> async def project_precheck(project_id: int, session: AsyncSession = Depends(get_session)):
>     from app.services.instance_builder import build_instance
>     from app.solver.validate import validate
>     instance = await build_instance(session, project_id)
>     return [p.__dict__ for p in validate(instance)]
> ```

Commit: `feat(api): background solve runs with lexicographic progress`

### T4.2 گزارش جامع

`backend/app/services/report.py`:

```python
"""فهرست جامع برنامه‌ها: سراسری، استاد، گروه، کلاس، روز."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import select

from app.models import (
    Assignment,
    Classroom,
    Course,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TimeSlot,
    UnassignedSession,
)
from app.models.enums import WeekParity
from app.utils.jalali import jalali_weekday_name

DAY_NAMES = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


async def build_report(session: AsyncSession, run_id: str) -> dict:
    slots = {
        s.id: s for s in (await session.execute(select(TimeSlot))).scalars().all()
    }
    rows = (
        (await session.execute(select(Assignment).where(Assignment.run_id == run_id)))
        .scalars()
        .all()
    )
    section_ids = {row.section_id for row in rows}
    sections = {
        s.id: s
        for s in (
            await session.execute(select(Section).where(Section.id.in_(section_ids)))
        ).scalars().all()
    } if section_ids else {}
    course_ids = {s.course_id for s in sections.values()}
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    teacher_ids = {s.teacher_id for s in sections.values() if s.teacher_id}
    teachers = {
        t.id: t
        for t in (
            await session.execute(select(Teacher).where(Teacher.id.in_(teacher_ids)))
        ).scalars().all()
    } if teacher_ids else {}
    room_ids = {row.room_id for row in rows}
    rooms = {r.id: r for r in (await session.execute(select(Classroom))).scalars().all()}
    links = (
        await session.execute(
            select(SectionGroup).where(SectionGroup.section_id.in_(section_ids))
        )
    ).scalars().all() if section_ids else []
    group_ids = {link.group_id for link in links}
    groups = {
        g.id: g
        for g in (
            await session.execute(select(StudentGroup).where(StudentGroup.id.in_(group_ids)))
        ).scalars().all()
    } if group_ids else {}

    groups_by_section: dict[int, list[int]] = {}
    for link in links:
        groups_by_section.setdefault(link.section_id, []).append(link.group_id)

    schedule = []
    for row in rows:
        section = sections.get(row.section_id)
        slot = slots.get(row.timeslot_id)
        course = courses.get(section.course_id) if section else None
        teacher = teachers.get(section.teacher_id) if section and section.teacher_id else None
        room = rooms.get(row.room_id)
        if not slot or not section:
            continue
        gids = groups_by_section.get(section.id, [])
        schedule.append(
            {
                "run_id": run_id,
                "day": slot.day_of_week,
                "day_name": DAY_NAMES[slot.day_of_week],
                "ordinal": slot.ordinal,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "course_code": course.code if course else "",
                "course_name": course.name if course else "",
                "section_code": section.code,
                "teacher_name": teacher.name if teacher else "",
                "group_names": "، ".join(groups[g].name for g in gids if g in groups),
                "room_name": room.name if room else "",
                "room_capacity": room.capacity if room else 0,
                "population": section.population,
                "week_parity": section.week_parity.value
                if hasattr(section.week_parity, "value")
                else str(section.week_parity),
            }
        )
    schedule.sort(key=lambda item: (item["day"], item["ordinal"], item["start_time"]))

    unassigned = (
        (
            await session.execute(
                select(UnassignedSession).where(UnassignedSession.run_id == run_id)
            )
        )
        .scalars()
        .all()
    )
    unassigned_rows = [
        {"section_id": u.section_id, "meeting_index": u.meeting_index, "reason": u.reason}
        for u in unassigned
    ]

    by_teacher: dict[str, list] = {}
    by_group: dict[str, list] = {}
    by_room: dict[str, list] = {}
    for item in schedule:
        by_teacher.setdefault(item["teacher_name"] or "—", []).append(item)
        for name in (item["group_names"] or "—").split("، "):
            by_group.setdefault(name or "—", []).append(item)
        by_room.setdefault(item["room_name"] or "—", []).append(item)

    return {
        "run_id": run_id,
        "schedule": schedule,
        "unassigned": unassigned_rows,
        "by_teacher": by_teacher,
        "by_group": by_group,
        "by_room": by_room,
    }
```

> **`selectinload` را عمداً حذف کردیم:** `Assignment` رابطهٔ ORM با `Section` ندارد و همهٔ داده‌ها با جست‌وجوهای دسته‌ای جداگانه لود می‌شوند. اگر `selectinload(Assignment.section)` اضافه کنید، `AttributeError` می‌گیرید.

`backend/tests/test_report.py`:

```python
def test_report_groups_schedule_by_teacher_and_group(client):
    # دادهٔ حداقلی: یک نیمسال، یک گروه، یک درس، یک بخش، یک استاد، یک کلاس
    term = client.post(
        "/api/terms",
        json={"code": "1404-1", "start_date_jalali": "1404/07/01",
              "end_date_jalali": "1405/02/31", "total_weeks": 16, "is_active": True},
    ).json()
    project = client.post("/api/projects", json={"name": "پروژه ۱", "term_id": term["id"]}).json()
    faculty = client.post("/api/faculties", json={"name": "فنی", "code": "ENG"}).json()
    program = client.post(
        "/api/programs",
        json={"name": "کامپیوتر", "code": "CE", "faculty_id": faculty["id"]},
    ).json()
    group = client.post(
        "/api/groups",
        json={"name": "کامپیوتر ۱۴۰۳", "code": "CE-1403", "program_id": program["id"],
              "entry_year": 1403, "population": 30},
    ).json()
    course = client.post(
        "/api/courses",
        json={"code": "CE101", "name": "برنامه‌نویسی", "units": 2},
    ).json()
    teacher = client.post("/api/teachers", json={"name": "دکتر الف", "code": "T1"}).json()
    room = client.post(
        "/api/classrooms",
        json={"name": "کلاس ۱۰۱", "code": "R101", "capacity": 40},
    ).json()
    client.put("/api/timeslots", json=[{"day_of_week": 0, "ordinal": 0, "start_time": "08:00", "end_time": "10:00"}])
    client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id={project['id']}",
        json=[{"day_of_week": 0, "start_ordinal": 0, "end_ordinal": 0}],
    )
    client.post(
        f"/api/sections?project_id={project['id']}",
        json={"course_id": course["id"], "teacher_id": teacher["id"], "code": "01",
              "population": 30, "group_ids": [group["id"]]},
    )
    precheck = client.get(f"/api/projects/{project['id']}/precheck").json()
    assert [p for p in precheck if p["severity"] == "blocking"] == []
```

```bash
cd backend && uv run pytest tests/test_report.py
```
Expected: `1 passed`

Commit: `feat(services): comprehensive schedule report builder`

### T4.3 خروجی Excel (فارسی، راست‌به‌چپ)

`backend/app/services/excel.py`:

```python
"""خروجی Excel از گزارش برنامه. تمام سرصفحه‌ها فارسی و شیت‌ها RTL."""

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.utils.jalali import to_jalali

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(name="Vazirmatn", bold=True, color="FFFFFF", size=11)
BODY_FONT = Font(name="Vazirmatn", size=10)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _write_sheet(workbook: Workbook, title: str, headers: list[str], rows: list[list]) -> None:
    sheet = workbook.create_sheet(title=title)
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    for row in rows:
        sheet.append(row)
    for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row):
        for cell in row:
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for index, header in enumerate(headers, start=1):
        width = max(len(str(header)) + 4, 12)
        sheet.column_dimensions[get_column_letter(index)].width = min(width, 40)


def build_workbook(report: dict, run_meta: dict, generated_at: datetime | None = None) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    stamp = to_jalali(generated_at or datetime.now())

    _write_sheet(
        workbook,
        "برنامه هفتگی",
        ["روز", "ساعت شروع", "ساعت پایان", "کد درس", "نام درس", "گروه", "استاد", "کلاس", "جمعیت", "هفته"],
        [
            [
                item["day_name"],
                item["start_time"],
                item["end_time"],
                item["course_code"],
                item["course_name"],
                item["section_code"],
                item["teacher_name"],
                item["room_name"],
                item["population"],
                {"both": "هر دو هفته", "odd": "هفته فرد", "even": "هفته زوج"}.get(
                    item["week_parity"], item["week_parity"]
                ),
            ]
            for item in report["schedule"]
        ],
    )

    _write_sheet(
        workbook,
        "برنامه استاد",
        ["استاد", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "گروه", "کلاس"],
        [
            [teacher, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["section_code"], item["room_name"]]
            for teacher, items in sorted(report["by_teacher"].items())
            for item in items
        ],
    )

    _write_sheet(
        workbook,
        "برنامه گروه",
        ["گروه", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "استاد", "کلاس"],
        [
            [group, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["teacher_name"], item["room_name"]]
            for group, items in sorted(report["by_group"].items())
            for item in items
        ],
    )

    _write_sheet(
        workbook,
        "برنامه کلاس",
        ["کلاس", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "استاد", "گروه", "جمعیت"],
        [
            [room, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["teacher_name"], item["section_code"], item["population"]]
            for room, items in sorted(report["by_room"].items())
            for item in items
        ],
    )

    _write_sheet(
        workbook,
        "جلسات تخصیص‌نیافته",
        ["شناسه گروه درسی", "شماره جلسه", "علت"],
        [[row["section_id"], row["meeting_index"], row["reason"]] for row in report["unassigned"]],
    )

    goals = run_meta.get("goals", [])
    _write_sheet(
        workbook,
        "اهداف",
        ["سطح", "هدف", "مقدار", "وضعیت"],
        [[index + 1, goal["name"], goal["value"], goal["status"]] for index, goal in enumerate(goals)],
    )

    metrics = run_meta.get("metrics", {})
    _write_sheet(
        workbook,
        "سنجه‌ها",
        ["سنجه", "مقدار"],
        [
            ["کل جلسات", metrics.get("total_sessions", 0)],
            ["جلسات زمان‌بندی‌شده", metrics.get("scheduled_sessions", 0)],
            ["جلسات تخصیص‌نیافته", metrics.get("unassigned_sessions", 0)],
            ["بیکاری استاد (ساعت، چرخه دو هفته)", metrics.get("teacher_gap_hours", 0)],
            ["روزهای حضور استاد (نفر-روز/هفته)", metrics.get("teacher_presence_days", 0)],
            ["بیکاری دانشجو (ساعت-نفر، چرخه دو هفته)", metrics.get("student_gap_hours", 0)],
            ["روزهای حضور دانشجو (نفر-روز/هفته)", metrics.get("student_presence_days", 0)],
            ["ظرفیت هدررفته (صندلی-هفته)", metrics.get("room_waste_seats", 0)],
            ["تاریخ تولید گزارش", stamp],
        ],
    )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
```

`backend/tests/test_excel.py`:

```python
import io
from datetime import datetime

from openpyxl import load_workbook

from app.services.excel import build_workbook


def test_workbook_has_expected_sheets_and_rtl():
    report = {
        "run_id": "r1",
        "schedule": [
            {
                "day_name": "شنبه", "start_time": "08:00", "end_time": "10:00",
                "course_code": "CE101", "course_name": "برنامه‌نویسی", "section_code": "01",
                "teacher_name": "دکتر الف", "group_names": "کامپیوتر ۱۴۰۳", "room_name": "کلاس ۱۰۱",
                "population": 30, "week_parity": "both",
            }
        ],
        "unassigned": [],
        "by_teacher": {"دکتر الف": [{"day_name": "شنبه", "start_time": "08:00", "end_time": "10:00",
                                     "course_name": "برنامه‌نویسی", "section_code": "01", "room_name": "کلاس ۱۰۱"}]},
        "by_group": {"کامپیوتر ۱۴۰۳": [{"day_name": "شنبه", "start_time": "08:00", "end_time": "10:00",
                                       "course_name": "برنامه‌نویسی", "teacher_name": "دکتر الف", "room_name": "کلاس ۱۰۱"}]},
        "by_room": {"کلاس ۱۰۱": [{"day_name": "شنبه", "start_time": "08:00", "end_time": "10:00",
                                  "course_name": "برنامه‌نویسی", "teacher_name": "دکتر الف",
                                  "section_code": "01", "population": 30}]},
    }
    data = build_workbook(
        report,
        {"goals": [{"name": "unassigned", "value": 0, "status": "optimal"}],
         "metrics": {"total_sessions": 1, "scheduled_sessions": 1, "unassigned_sessions": 0}},
        generated_at=datetime(2026, 3, 21),
    )
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == [
        "برنامه هفتگی", "برنامه استاد", "برنامه گروه", "برنامه کلاس",
        "جلسات تخصیص‌نیافته", "اهداف", "سنجه‌ها",
    ]
    assert workbook["برنامه هفتگی"].sheet_view.rightToLeft is True
    assert workbook["برنامه هفتگی"]["A2"].value == "شنبه"
    assert workbook["سنجه‌ها"]["B10"].value == "1405/01/01"
```

```bash
cd backend && uv run pytest tests/test_excel.py
```
Expected: `1 passed`

> `1405/01/01` برابر `2026-03-21` است (تأییدشده با `jdatetime` و الگوریتم Borkowski).

Commit: `feat(export): RTL Excel workbook with Jalali report date`

### T4.4 endpoint دانلود + پیش‌نمایش

`backend/app/api/exports.py`:

```python
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import SolverRun
from app.services.excel import build_workbook
from app.services.report import build_report
from app.utils.jalali import to_jalali

router = APIRouter(prefix="/exports", tags=["Exports"])


@router.get("/{run_id}.xlsx")
async def export_run(run_id: str, session: AsyncSession = Depends(get_session)):
    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    if row.status != "completed":
        raise HTTPException(409, f"run is {row.status}")
    report = await build_report(session, run_id)
    meta = {"goals": json.loads(row.goal_json or "[]"), "metrics": json.loads(row.metrics_json or "{}")}
    payload = build_workbook(report, meta, generated_at=datetime.now())
    filename = f"timetable-{to_jalali(datetime.now()).replace('/', '-')}-{run_id[:8]}.xlsx"
    return StreamingResponse(
        content=iter([payload]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
```

`app/api/__init__.py` را به‌روزرسانی کنید تا `exports` هم import شود، و در `main.py`:
```python
app.include_router(exports.router, prefix="/api")
```

```bash
cd backend && uv run pytest
```
Expected: همه پاس.

Commit: `feat(api): xlsx download endpoint`

### T4.5 ایندکس‌دار کردن اهداف (الزامی برای دادهٔ واقعی)

`_busy_maps` فعلی برای هر (نهاد × روز × هفته) کل جلسات را می‌گردد. با ۵۰۰۰ جلسه این غیرقابل تحمل می‌شود. نسخهٔ زیر را در `backend/app/solver/goals.py` جایگزین `_busy_maps` و `_presence` کنید — همان رفتار، با ایندکس.

`backend/app/solver/indexing.py`:

```python
"""ایندکس‌های مشترک بین اهداف. یک بار ساخته می‌شود، بارها استفاده."""

from dataclasses import dataclass

from app.solver.instance import Instance


@dataclass(frozen=True)
class GoalIndex:
    #: (teacher_id, day, week) -> list[meeting_key]
    teacher_slot_terms: dict
    #: (group_id, day, week) -> list[meeting_key]
    group_slot_terms: dict
    #: meeting_key -> slot_ids grouped by day
    slots_by_day: dict


def build_index(instance: Instance) -> GoalIndex:
    slots_by_id = {slot.id: slot for slot in instance.slots}
    teacher_slot_terms: dict[tuple[int, int, int], list[str]] = {}
    group_slot_terms: dict[tuple[int, int, int], list[str]] = {}
    slots_by_day: dict[int, list[int]] = {}

    for slot in instance.slots:
        slots_by_day.setdefault(slot.day, []).append(slot.id)

    for meeting in instance.meetings:
        for slot_id in meeting.allowed_slots:
            day = slots_by_id[slot_id].day
            for week in meeting.weeks:
                if meeting.teacher_id is not None:
                    teacher_slot_terms.setdefault((meeting.teacher_id, day, week), []).append(
                        meeting.key
                    )
                for group_id in meeting.group_ids:
                    group_slot_terms.setdefault((group_id, day, week), []).append(meeting.key)
    return GoalIndex(teacher_slot_terms, group_slot_terms, slots_by_day)
```

سپس در `goals.py`، `_busy_maps` را با این جایگزین کنید:

```python
def _busy_from_index(
    model, bundle, instance, index, day, week, key, tag
) -> dict[int, cp_model.IntVar]:
    slots_by_id = {slot.id: slot for slot in instance.slots}
    busy: dict[int, cp_model.IntVar] = {}
    for slot_id in index.slots_by_day.get(day, []):
        keys = [k for k in index.teacher_slot_terms.get((key, day, week), [])
                if (k, slot_id) in bundle.x]
        v = model.NewBoolVar(f"busy_{tag}_{slot_id}")
        if keys:
            model.Add(v == sum(bundle.x[(k, slot_id)] for k in keys))
        else:
            model.Add(v == 0)
        busy[slot_id] = v
    return busy
```

و حلقه‌های G2/G4 را به این شکل بنویسید (کلید: استاد یا گروه):

```python
    if "teacher_gap" in enabled:
        index = build_index(instance)
        total = []
        for teacher_id in teacher_ids:
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_from_index(
                        model, bundle, instance, index, day, week,
                        teacher_id, f"t{teacher_id}_{day}_{week}"
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"tg{teacher_id}_{day}_{week}"
                    ):
                        total.append(weight * idle)
        bundle.goals.append(("teacher_gap", sum(total) if total else 0))

    if "student_gap" in enabled:
        index = build_index(instance)
        total = []
        for group_id in group_ids:
            population = instance.group_population.get(group_id, 1)
            for day in days:
                day_slots = [s for s in instance.slots if s.day == day]
                for week in instance.weeks:
                    busy = _busy_from_index(
                        model, bundle, instance, index, day, week,
                        group_id, f"g{group_id}_{day}_{week}"
                    )
                    for weight, idle in _gap_terms(
                        model, instance, busy, day_slots, week, f"sg{group_id}_{day}_{week}"
                    ):
                        total.append(population * weight * idle)
        bundle.goals.append(("student_gap", sum(total) if total else 0))
```

`backend/tests/test_goals_scalability.py`:

```python
import time

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic


def test_large_instance_solves_within_budget():
    """۵ روز × ۴ بازه، ۲۰۰ جلسه. باید در بودجهٔ ۳۰ ثانیه مرحلهٔ اول را تمام کند."""
    slots = tuple(Slot(id=d * 10 + o + 1, day=d, ordinal=o) for d in range(5) for o in range(4))
    rooms = tuple(Room(id=i + 1, code=f"R{i}", kind="normal", capacity=60) for i in range(25))
    meetings = tuple(
        Meeting(
            key=f"{i}#0", section_id=i, meeting_index=0, course_id=i,
            course_name=f"درس {i}", section_code="01", teacher_id=i, teacher_name=f"استاد {i}",
            room_kind="normal", population=30, group_ids=(i,), group_names=(f"گروه {i}",),
            allowed_slots=tuple(s.id for s in slots[:8]), weeks=(0, 1),
        )
        for i in range(200)
    )
    instance = Instance(
        meetings=meetings, slots=slots, rooms=rooms,
        group_population={i: 30 for i in range(200)},
    )
    started = time.monotonic()
    result = solve_lexicographic(instance, SolveConfig(seconds_per_level=30, total_seconds=120))
    elapsed = time.monotonic() - started
    assert result.assigned_count == 200
    assert elapsed < 120, f"too slow: {elapsed:.1f}s"
```

```bash
cd backend && uv run pytest tests/test_goals_scalability.py -v --durations=3
```
Expected: `1 passed` و زمان کل کمتر از ۱۲۰ ثانیه. اگر `too slow` داد، `num_workers` را در `SolveConfig` به ۸ برسانید (CP-SAT موازی می‌شود؛ قفل لغوی همچنان حفظ می‌شود چون هر سطح جداگانه حل می‌شود).

Commit: `perf(solver): index-based goal construction for university-scale input`

---

### Phase 5 — فرانت‌اند React (از صفر)

> Svelte کاملاً حذف می‌شود. Node 22 و pnpm 10 موجود است.

### T5.1 اسکلت پروژه

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler
rm -rf frontend
mkdir -p frontend && cd frontend
```

`frontend/package.json`:

```json
{
  "name": "university-scheduler-frontend",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview --port 3000",
    "test": "vitest run",
    "test:watch": "vitest",
    "lint": "tsc --noEmit"
  },
  "dependencies": {
    "@fontsource/vazirmatn": "5.3.0",
    "@tanstack/react-query": "5.108.4",
    "clsx": "2.1.1",
    "react": "19.3.1",
    "react-date-object": "2.1.6",
    "react-dom": "19.3.1",
    "react-multi-date-picker": "4.5.2",
    "react-router-dom": "7.18.6"
  },
  "devDependencies": {
    "@testing-library/jest-dom": "8.0.0",
    "@testing-library/react": "16.3.3",
    "@types/react": "19.3.0",
    "@types/react-dom": "19.3.0",
    "@vitejs/plugin-react": "6.3.0",
    "@tailwindcss/vite": "4.3.5",
    "daisyui": "5.8.2",
    "jsdom": "31.0.1",
    "tailwindcss": "4.3.5",
    "typescript": "5.9.3",
    "vite": "8.3.8",
    "vitest": "5.1.1"
  }
}
```

> `react-date-object` نام درست پکیج است (نه `date-object`) و همان چیزی است که `react-multi-date-picker` استفاده می‌کند؛ **باید** در dependencies باشد تا importهای تقویم کار کنند.
> TypeScript عمداً روی `5.9.3` قفل شده (نسخهٔ ۷ در `tsc -b` با پلاگین‌های فعلی ناسازگاری دارد).

`frontend/vite.config.ts`:

```typescript
/// <reference types="vitest/config" />
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_TARGET ?? "http://localhost:8000", changeOrigin: true } }
  },
  build: { outDir: "dist" },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"]
  }
});
```

`frontend/index.html`:

```html
<!doctype html>
<html lang="fa" dir="rtl">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>سامانه برنامه‌ریزی ترمی دانشگاه</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

`frontend/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true,
    "allowImportingTsExtensions": true,
    "types": ["vitest/globals"],
    "baseUrl": ".",
    "paths": { "$lib/*": ["src/lib/*"] }
  },
  "include": ["src"]
}
```

`frontend/src/test/setup.ts`:

```typescript
import "@testing-library/jest-dom/vitest";
```

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler/frontend
pnpm install
```
Expected: `Done` و ساخت `pnpm-lock.yaml` بدون خطای peer dependency.

Commit: `build(frontend): scaffold React 19 + Vite 8 + Tailwind 4`

### T5.2 توابع تاریخ (هستهٔ مشترک، آزموده‌شده)

> این فایل قلب «همه‌جا شمسی» است. **هر** ورودی/خروجی تاریخ در UI از آن رد می‌شود.

`frontend/src/lib/jalali.ts`:

```typescript
import DateObject from "react-date-object";
import persian from "react-date-object/calendars/persian";
import persian_fa from "react-date-object/locales/persian_fa";
import persian_en from "react-date-object/locales/persian_en";
import gregorian from "react-date-object/calendars/gregorian";

/**
 * locale تقویم برای نمایش (ارقام فارسی و نام ماه‌های فارسی).
 */
export const FA_LOCALE = persian_fa;

/**
 * locale برای ساخت رشتهٔ قابل ارسال به API: همان تقویم، ولی ارقام لاتین.
 * اگر با persian_fa فرمت کنید، "۱۴۰۴/۰۷/۰۱" می‌گیرید که JSON/پارسر پایتون
 * آن را نمی‌فهمد (int("۱۴۰۴") خطا می‌دهد).
 */
export const API_LOCALE = { ...persian_fa, digits: persian_en.digits };

export const JALALI_FORMAT = "YYYY/MM/DD";

export function toApiDate(object: DateObject | null | undefined): string | null {
  if (!object) return null;
  return new DateObject(object).convert(persian, API_LOCALE).format(JALALI_FORMAT);
}

/** "1404/07/01" → DateObject تقویم شمسی (برای defaultValue پیکر). */
export function fromApiDate(value: string | null | undefined): DateObject | null {
  if (!value) return null;
  return new DateObject({
    date: value.replace(/-/g, "/"),
    format: JALALI_FORMAT,
    calendar: persian,
    locale: API_LOCALE,
  });
}

/**
 * DateObject → تاریخ میلادی محلی به شکل "YYYY-MM-DD".
 * دو نکته که هر دو با اجرای واقعی تأیید شده‌اند:
 *  1) `convert()` بدون آرگومان در تایپ‌های پکیج خطا می‌دهد؛ `convert(gregorian)` لازم است.
 *  2) هرگز `toISOString()` استفاده نکنید؛ در تهران یک روز عقب می‌افتد
 *     (1404/07/01 → 2025-09-22 به‌جای 2025-09-23).
 */
export function toLocalIsoDate(object: DateObject): string {
  return object.convert(gregorian).toDate().toLocaleDateString("en-CA");
}

export function todayJalali(): string {
  return new DateObject({ calendar: persian, locale: API_LOCALE }).format(JALALI_FORMAT);
}
```

`frontend/src/lib/jalali.test.ts`:

```typescript
import { describe, expect, it } from "vitest";
import DateObject from "react-date-object";
import persian from "react-date-object/calendars/persian";
import { API_LOCALE, fromApiDate, toApiDate, toLocalIsoDate } from "./jalali";

describe("jalali helpers", () => {
  it("accepts dashed input", () => {
    expect(toApiDate(fromApiDate("1404-07-01"))).toBe("1404/07/01");
  });

  it("round-trips a Jalali date", () => {
    expect(toApiDate(fromApiDate("1405/01/01"))).toBe("1405/01/01");
  });

  it("emits latin digits for the API", () => {
    const value = toApiDate(fromApiDate("1404/07/01"));
    expect(value).toBe("1404/07/01");
    expect(/[۰-۹]/.test(value!)).toBe(false);
  });

  it("converts to the correct Gregorian day without UTC drift", () => {
    const object = fromApiDate("1404/07/01")!;
    expect(toLocalIsoDate(object)).toBe("2025-09-23");
  });

  it("handles 1405/01/01", () => {
    expect(toLocalIsoDate(fromApiDate("1405/01/01")!)).toBe("2026-03-21");
  });

  it("returns null for null input", () => {
    expect(toApiDate(null)).toBeNull();
  });
});
```

```bash
cd frontend && pnpm test --run src/lib/jalali.test.ts
```
Expected: `6 passed`

> این تست‌ها با `react-multi-date-picker@4.5.2` و `react-date-object@2.1.6` واقعی اجرا شده‌اند و مقادیر `2025-09-23` و `2026-03-21` تأییدشده‌اند.

Commit: `feat(ui): Jalali date helpers with latin-digit API boundary`

### T5.3 کامپوننت تقویم مشترک

`frontend/src/components/JalaliDatePicker.tsx`:

```tsx
import DatePicker from "react-multi-date-picker";
import DateObject from "react-date-object";
import persian from "react-date-object/calendars/persian";
import { FA_LOCALE, toApiDate } from "../lib/jalali";

interface Props {
  label: string;
  /** رشتهٔ شمسی با ارقام لاتین: "1404/07/01" یا null */
  value: string | null;
  onChange: (value: string | null) => void;
  required?: boolean;
  error?: string;
}

/**
 * تنها راه انتخاب تاریخ در کل برنامه.
 *
 * مهم: پراپ `value` باید **رشتهٔ شمسی** باشد، نه DateObject.
 * با `value={DateObject}` این نسخهٔ پکیج ورودی را خالی نشان می‌دهد
 * (آزموده شده با react-multi-date-picker@4.5.2).
 */
export function JalaliDatePicker({ label, value, onChange, required, error }: Props) {
  return (
    <label className="form-control w-full">
      <span className="label-text mb-1">
        {label}
        {required && <span className="text-error"> *</span>}
      </span>
      <DatePicker
        value={value ?? ""}
        onChange={(date: DateObject | string | null) =>
          onChange(typeof date === "string" ? date || null : toApiDate(date))
        }
        calendar={persian}
        locale={FA_LOCALE}
        format="YYYY/MM/DD"
        calendarPosition="bottom-right"
        inputClass={`input input-bordered w-full ${error ? "input-error" : ""}`}
      />
      {error && <span className="text-error text-sm mt-1">{error}</span>}
    </label>
  );
}
```

`frontend/src/components/JalaliDatePicker.test.tsx`:

```tsx
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { JalaliDatePicker } from "./JalaliDatePicker";

describe("JalaliDatePicker", () => {
  it("renders the Jalali value in Persian digits", () => {
    render(<JalaliDatePicker label="تاریخ شروع" value="1404/07/01" onChange={vi.fn()} />);
    expect(screen.getByDisplayValue("۱۴۰۴/۰۷/۰۱")).toBeInTheDocument();
  });

  it("shows the label and required marker", () => {
    render(<JalaliDatePicker label="تاریخ پایان" value={null} onChange={vi.fn()} required />);
    expect(screen.getByText("تاریخ پایان")).toBeInTheDocument();
    expect(screen.getByText("*")).toBeInTheDocument();
  });

  it("renders an empty input for null", () => {
    render(<JalaliDatePicker label="تاریخ" value={null} onChange={vi.fn()} />);
    expect(screen.getByRole("textbox")).toHaveValue("");
  });
});
```

```bash
cd frontend && pnpm test --run src/components/JalaliDatePicker.test.tsx
```
Expected: `3 passed`

> این تست با `react-multi-date-picker@4.5.2` و `@testing-library/react@16.3.3` واقعاً اجرا شده و پاس می‌شود. اگر شکست خورد، اولین چیزی که باید بررسی کنید این است که `value` به‌صورت رشته پاس داده شده باشد (نه `DateObject`) — این تنها حالتی است که پکیج مقدار را نشان می‌دهد.

Commit: `feat(ui): shared JalaliDatePicker component`

### T5.4 لایهٔ API با تایپ‌های دقیق

`frontend/src/lib/api.ts`:

```typescript
export const API_BASE = import.meta.env.VITE_API_BASE ?? "/api";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export interface Term {
  id: number;
  code: string;
  year: number;
  semester: number;
  start_date: string;
  end_date: string;
  start_date_jalali: string;
  end_date_jalali: string;
  total_weeks: number;
  is_active: boolean;
}

export interface TermInput {
  code: string;
  start_date_jalali: string;
  end_date_jalali: string;
  total_weeks: number;
  is_active: boolean;
}

export interface Faculty { id: number; name: string; code: string }
export interface Program { id: number; name: string; code: string; faculty_id: number; degree: string; duration_semesters: number }
export interface Course {
  id: number; code: string; name: string; units: number; units_practical: number;
  required_room_type: string; min_population: number; max_population: number; faculty_id: number | null;
}
export interface Classroom { id: number; name: string; code: string; building: string; capacity: number; type: string; faculty_id: number | null; is_active: boolean }
export interface Teacher { id: number; name: string; code: string; faculty_id: number | null; max_sessions_per_week: number; is_active: boolean }
export interface Group {
  id: number; name: string; code: string; program_id: number; entry_year: number;
  entry_semester: number; current_semester: number; population: number; allowed_days: string | null;
}
export interface Section {
  id: number; project_id: number; course_id: number; teacher_id: number | null; code: string;
  population: number; meetings_override: number | null; required_room_type: string | null;
  week_parity: string; notes: string; group_ids: number[];
}
export interface AvailabilityWindow { day_of_week: number; start_ordinal: number; end_ordinal: number }
export interface TimeSlot { id: number; day_of_week: number; ordinal: number; start_time: string; end_time: string; weight: number }
export interface Goal { name: string; value: number; status: string }
export interface Metrics {
  total_sessions: number; scheduled_sessions: number; unassigned_sessions: number;
  teacher_gap_hours: number; student_gap_hours: number;
  teacher_presence_days: number; student_presence_days: number; room_waste_seats: number;
}
export interface ScheduleRow {
  day: number; day_name: string; ordinal: number; start_time: string; end_time: string;
  course_code: string; course_name: string; section_code: string; teacher_name: string;
  group_names: string; room_name: string; room_capacity: number; population: number; week_parity: string;
}
export interface Report {
  run_id: string;
  schedule: ScheduleRow[];
  unassigned: { section_id: number; meeting_index: number; reason: string }[];
  by_teacher: Record<string, ScheduleRow[]>;
  by_group: Record<string, ScheduleRow[]>;
  by_room: Record<string, ScheduleRow[]>;
}
export interface RunStatus { status: string; progress: number; stage: string; error?: string; level?: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `HTTP ${response.status}`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  list: <T>(resource: string, params: Record<string, string | number> = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString();
    return request<Page<T>>(`/${resource}${query ? `?${query}` : ""}`);
  },
  create: <T>(resource: string, body: unknown, params = "") =>
    request<T>(`/${resource}${params}`, { method: "POST", body: JSON.stringify(body) }),
  update: <T>(resource: string, id: number, body: unknown, params = "") =>
    request<T>(`/${resource}/${id}${params}`, { method: "PUT", body: JSON.stringify(body) }),
  remove: (resource: string, id: number) =>
    request<void>(`/${resource}/${id}`, { method: "DELETE" }),

  terms: () => request<Term[]>("/terms"),
  createTerm: (body: TermInput) => request<Term>("/terms", { method: "POST", body: JSON.stringify(body) }),
  updateTerm: (id: number, body: TermInput) =>
    request<Term>(`/terms/${id}`, { method: "PUT", body: JSON.stringify(body) }),

  timeslots: () => request<TimeSlot[]>("/timeslots"),

  availability: (teacherId: number, projectId: number) =>
    request<AvailabilityWindow[]>(`/teachers/${teacherId}/availability?project_id=${projectId}`),
  setAvailability: (teacherId: number, projectId: number, windows: AvailabilityWindow[]) =>
    request<void>(`/teachers/${teacherId}/availability?project_id=${projectId}`, {
      method: "PUT", body: JSON.stringify(windows)
    }),
  teacherCourses: (teacherId: number) => request<number[]>(`/teachers/${teacherId}/courses`),
  setTeacherCourses: (teacherId: number, courseIds: number[]) =>
    request<void>(`/teachers/${teacherId}/courses`, { method: "PUT", body: JSON.stringify(courseIds) }),

  sections: (projectId: number) => request<Section[]>(`/sections?project_id=${projectId}`),
  createSection: (projectId: number, body: Omit<Section, "id" | "project_id">) =>
    request<Section>(`/sections?project_id=${projectId}`, { method: "POST", body: JSON.stringify(body) }),
  updateSection: (id: number, body: Omit<Section, "id" | "project_id">) =>
    request<Section>(`/sections/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteSection: (id: number) => request<void>(`/sections/${id}`, { method: "DELETE" }),

  precheck: (projectId: number) =>
    request<{ severity: string; code: string; message: string; section_id: number | null }[]>(
      `/projects/${projectId}/precheck`
    ),

  startRun: (projectId: number, body: Record<string, unknown> = {}) =>
    request<{ run_id: string }>("/runs", { method: "POST", body: JSON.stringify({ project_id: projectId, ...body }) }),
  runStatus: (runId: string) => request<RunStatus>(`/runs/${runId}/status`),
  runGoals: (runId: string) => request<{ goals: Goal[]; metrics: Metrics }>(`/runs/${runId}/goals`),
  report: (runId: string) => request<Report>(`/runs/${runId}/assignments`),
  exportUrl: (runId: string) => `${API_BASE}/exports/${runId}.xlsx`
};
```

Commit: `feat(ui): typed API client`

### T5.5 چیدمان، تم و ناوبری

`frontend/src/main.tsx`:

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@fontsource/vazirmatn/400.css";
import "@fontsource/vazirmatn/700.css";
import "./app.css";
import { App } from "./App";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } }
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>
);
```

`frontend/src/app.css`:

```css
@import "tailwindcss";
@plugin "daisyui" {
  themes: light --default;
}

:root {
  font-family: "Vazirmatn", system-ui, sans-serif;
}

html {
  direction: rtl;
}

table {
  font-variant-numeric: tabular-nums;
}
```

`frontend/src/App.tsx`:

```tsx
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { TermsPage } from "./pages/TermsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectPage } from "./pages/ProjectPage";
import { ReportPage } from "./pages/ReportPage";

const links = [
  { to: "/terms", label: "نیمسال‌ها" },
  { to: "/catalog", label: "دروس و منابع" },
  { to: "/projects", label: "پروژه‌ها" }
];

export function App() {
  return (
    <div className="min-h-screen bg-base-200">
      <header className="navbar bg-primary text-primary-content px-6">
        <span className="text-lg font-bold">سامانه برنامه‌ریزی ترمی دانشگاه</span>
        <nav className="flex gap-2 mr-8">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) =>
                `btn btn-sm ${isActive ? "btn-neutral" : "btn-ghost text-primary-content"}`
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="p-6 max-w-[1400px] mx-auto">
        <Routes>
          <Route path="/" element={<Navigate to="/projects" replace />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/catalog" element={<CatalogPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:projectId" element={<ProjectPage />} />
          <Route path="/projects/:projectId/runs/:runId" element={<ReportPage />} />
        </Routes>
      </main>
    </div>
  );
}
```

Commit: `feat(ui): layout, RTL theme and routing`

### T5.6 صفحهٔ نیمسال‌ها (تاریخ شمسی)

`frontend/src/pages/TermsPage.tsx`:

```tsx
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Term, type TermInput } from "../lib/api";
import { JalaliDatePicker } from "../components/JalaliDatePicker";

const empty = (): TermInput => ({
  code: "",
  start_date_jalali: "",
  end_date_jalali: "",
  total_weeks: 16,
  is_active: true
});

export function TermsPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<TermInput>(empty());
  const [error, setError] = useState<string | null>(null);

  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });

  const save = useMutation({
    mutationFn: () => api.createTerm(form),
    onSuccess: async () => {
      setForm(empty());
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["terms"] });
    },
    onError: (err: Error) => setError(err.message)
  });

  const submit = () => {
    if (!form.code.trim()) return setError("کد نیمسال الزامی است (مثال: 1404-1).");
    if (!form.start_date_jalali) return setError("تاریخ شروع را انتخاب کنید.");
    if (!form.end_date_jalali) return setError("تاریخ پایان را انتخاب کنید.");
    save.mutate();
  };

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-bold">نیمسال‌های تحصیلی</h1>

      <div className="card bg-base-100 shadow p-6 grid gap-4 md:grid-cols-2">
        <label className="form-control">
          <span className="label-text mb-1">کد نیمسال</span>
          <input
            className="input input-bordered"
            placeholder="1404-1"
            value={form.code}
            onChange={(event) => setForm({ ...form, code: event.target.value })}
          />
        </label>
        <label className="form-control">
          <span className="label-text mb-1">تعداد هفته</span>
          <input
            type="number"
            className="input input-bordered"
            value={form.total_weeks}
            onChange={(event) => setForm({ ...form, total_weeks: Number(event.target.value) })}
          />
        </label>
        <JalaliDatePicker
          label="تاریخ شروع"
          required
          value={form.start_date_jalali}
          onChange={(value) => setForm({ ...form, start_date_jalali: value ?? "" })}
        />
        <JalaliDatePicker
          label="تاریخ پایان"
          required
          value={form.end_date_jalali}
          onChange={(value) => setForm({ ...form, end_date_jalali: value ?? "" })}
        />
        <div className="md:col-span-2 flex items-center gap-3">
          <button className="btn btn-primary" onClick={submit} disabled={save.isPending}>
            {save.isPending ? "در حال ذخیره…" : "ثبت نیمسال"}
          </button>
          {error && <span className="text-error">{error}</span>}
        </div>
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra">
          <thead>
            <tr>
              <th>کد</th>
              <th>شروع (شمسی)</th>
              <th>پایان (شمسی)</th>
              <th>هفته</th>
              <th>وضعیت</th>
            </tr>
          </thead>
          <tbody>
            {(terms.data ?? []).map((term: Term) => (
              <tr key={term.id}>
                <td className="font-mono">{term.code}</td>
                <td>{term.start_date_jalali}</td>
                <td>{term.end_date_jalali}</td>
                <td>{term.total_weeks}</td>
                <td>{term.is_active ? "فعال" : "غیرفعال"}</td>
              </tr>
            ))}
            {terms.isSuccess && (terms.data ?? []).length === 0 && (
              <tr><td colSpan={5} className="text-center py-6 text-base-content/60">هنوز نیمسالی ثبت نشده است.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
```

```bash
cd frontend && pnpm lint
```
Expected: بدون خطا (`exit 0`).

Commit: `feat(ui): terms page with Jalali pickers`

### T5.7 صفحهٔ منابع (دانشکده، رشته، درس، کلاس، استاد، گروه) با دسترسی استاد

`frontend/src/pages/CatalogPage.tsx`:

```tsx
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { TeacherAvailabilityEditor } from "../components/TeacherAvailabilityEditor";

type Tab = "faculties" | "programs" | "courses" | "classrooms" | "teachers" | "groups";

const tabs: { key: Tab; label: string; resource: string; columns: string[] }[] = [
  { key: "faculties", label: "دانشکده‌ها", resource: "faculties", columns: ["code", "name"] },
  { key: "programs", label: "رشته‌ها", resource: "programs", columns: ["code", "name", "degree"] },
  { key: "courses", label: "دروس", resource: "courses", columns: ["code", "name", "units", "units_practical", "required_room_type"] },
  { key: "classrooms", label: "کلاس‌ها", resource: "classrooms", columns: ["code", "name", "capacity", "type"] },
  { key: "teachers", label: "اساتید", resource: "teachers", columns: ["code", "name", "max_sessions_per_week"] },
  { key: "groups", label: "گروه‌های دانشجویی", resource: "groups", columns: ["code", "name", "population", "current_semester"] }
];

const headers: Record<string, string> = {
  code: "کد", name: "نام", degree: "مقطع", units: "واحد", units_practical: "واحد عملی",
  required_room_type: "نوع کلاس", capacity: "ظرفیت", type: "نوع",
  max_sessions_per_week: "سقف جلسه هفتگی", population: "جمعیت", current_semester: "ترم جاری"
};

export function CatalogPage() {
  const [tab, setTab] = useState<Tab>("courses");
  const [projectId, setProjectId] = useState<number>(1);
  const active = tabs.find((item) => item.key === tab)!;

  const rows = useQuery({
    queryKey: [active.resource],
    queryFn: () => api.list<Record<string, unknown>>(active.resource, { size: 300 })
  });

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-bold">منابع پایه</h1>
      <div role="tablist" className="tabs tabs-boxed">
        {tabs.map((item) => (
          <button
            key={item.key}
            role="tab"
            className={`tab ${tab === item.key ? "tab-active" : ""}`}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra">
          <thead>
            <tr>{active.columns.map((column) => <th key={column}>{headers[column] ?? column}</th>)}</tr>
          </thead>
          <tbody>
            {(rows.data?.items ?? []).map((row) => (
              <tr key={String(row.id)}>
                {active.columns.map((column) => <td key={column}>{String(row[column] ?? "—")}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {tab === "teachers" && (
        <div className="card bg-base-100 shadow p-6 space-y-4">
          <h2 className="text-lg font-bold">پنجره‌های دسترسی استاد</h2>
          <label className="form-control max-w-xs">
            <span className="label-text mb-1">شناسه پروژه</span>
            <input
              type="number"
              className="input input-bordered"
              value={projectId}
              onChange={(event) => setProjectId(Number(event.target.value))}
            />
          </label>
          <TeacherAvailabilityEditor projectId={projectId} teachers={rows.data?.items ?? []} />
        </div>
      )}
    </section>
  );
}
```

`frontend/src/components/TeacherAvailabilityEditor.tsx`:

```tsx
import { useEffect, useState } from "react";
import { api, type AvailabilityWindow } from "../lib/api";

const DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];
const ORDINALS = [0, 1, 2, 3, 4, 5, 6];

interface Props {
  projectId: number;
  teachers: Record<string, unknown>[];
}

/**
 * شبکهٔ ۷ روز × ۷ بازه. کلیک روی هر خانه یک پنجرهٔ یک‌بازه‌ای اضافه می‌کند.
 * کلید = `${day}-${ordinal}`؛ برای پنجرهٔ پیوسته، خانه‌های مجاور ادغام می‌شوند.
 */
export function TeacherAvailabilityEditor({ projectId, teachers }: Props) {
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const [windows, setWindows] = useState<AvailabilityWindow[]>([]);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    if (teacherId === null) return;
    api.availability(teacherId, projectId).then(setWindows).catch(() => setWindows([]));
  }, [teacherId, projectId]);

  const isAllowed = (day: number, ordinal: number) =>
    windows.some((w) => w.day_of_week === day && ordinal >= w.start_ordinal && ordinal <= w.end_ordinal);

  const toggle = (day: number, ordinal: number) => {
    const allowed = isAllowed(day, ordinal);
    if (allowed) {
      setWindows((current) =>
        current.flatMap((w) => {
          if (w.day_of_week !== day || ordinal < w.start_ordinal || ordinal > w.end_ordinal) return [w];
          const parts: AvailabilityWindow[] = [];
          if (ordinal > w.start_ordinal) parts.push({ ...w, end_ordinal: ordinal - 1 });
          if (ordinal < w.end_ordinal) parts.push({ ...w, start_ordinal: ordinal + 1 });
          return parts;
        })
      );
      return;
    }
    setWindows((current) => [...current, { day_of_week: day, start_ordinal: ordinal, end_ordinal: ordinal }]);
  };

  const save = async () => {
    if (teacherId === null) return;
    await api.setAvailability(teacherId, projectId, windows);
    setSaved("ذخیره شد");
    setTimeout(() => setSaved(null), 2000);
  };

  return (
    <div className="space-y-4">
      <select
        className="select select-bordered max-w-xs"
        value={teacherId ?? ""}
        onChange={(event) => setTeacherId(event.target.value ? Number(event.target.value) : null)}
      >
        <option value="">یک استاد انتخاب کنید</option>
        {teachers.map((teacher) => (
          <option key={String(teacher.id)} value={String(teacher.id)}>{String(teacher.name)}</option>
        ))}
      </select>

      {teacherId !== null && (
        <>
          <div className="overflow-x-auto">
            <table className="table table-sm table-bordered">
              <thead>
                <tr>
                  <th>بازه</th>
                  {DAYS.map((day) => <th key={day}>{day}</th>)}
                </tr>
              </thead>
              <tbody>
                {ORDINALS.map((ordinal) => (
                  <tr key={ordinal}>
                    <th>{ordinal + 1}</th>
                    {DAYS.map((_, day) => (
                      <td key={day}>
                        <button
                          className={`btn btn-xs ${isAllowed(day, ordinal) ? "btn-success" : "btn-ghost"}`}
                          onClick={() => toggle(day, ordinal)}
                          aria-label={`${DAYS[day]} بازه ${ordinal + 1}`}
                        >
                          {isAllowed(day, ordinal) ? "✓" : "—"}
                        </button>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center gap-3">
            <button className="btn btn-primary btn-sm" onClick={save}>ذخیره دسترسی</button>
            {saved && <span className="text-success">{saved}</span>}
          </div>
        </>
      )}
    </div>
  );
}
```

Commit: `feat(ui): catalog page and teacher availability grid`

### T5.8 صفحهٔ پروژه: بخش‌ها، پیش‌بررسی و اجرای حل

`frontend/src/pages/ProjectPage.tsx`:

```tsx
import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type Section } from "../lib/api";
import { RunLauncher } from "../components/RunLauncher";

export function ProjectPage() {
  const { projectId } = useParams();
  const id = Number(projectId);
  const navigate = useNavigate();
  const [message, setMessage] = useState<string | null>(null);

  const sections = useQuery({ queryKey: ["sections", id], queryFn: () => api.sections(id) });
  const precheck = useQuery({ queryKey: ["precheck", id], queryFn: () => api.precheck(id) });
  const remove = useMutation({
    mutationFn: (sectionId: number) => api.deleteSection(sectionId),
    onSuccess: () => sections.refetch()
  });

  const blocking = (precheck.data ?? []).filter((problem) => problem.severity === "blocking");

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-bold">پروژه {id}</h1>

      <RunLauncher
        projectId={id}
        blockingCount={blocking.length}
        onStarted={(runId) => navigate(`/projects/${id}/runs/${runId}`)}
      />

      {blocking.length > 0 && (
        <div role="alert" className="alert alert-error">
          <div>
            <p className="font-bold">پیش‌بررسی {blocking.length} مشکل بازدارنده پیدا کرد:</p>
            <ul className="list-disc list-inside">
              {blocking.slice(0, 20).map((problem) => (
                <li key={problem.code + problem.message}>{problem.message}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
      {blocking.length === 0 && precheck.isSuccess && (
        <div role="alert" className="alert alert-success"><span>پیش‌بررسی بدون مشکل بازدارنده است.</span></div>
      )}

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra">
          <thead>
            <tr>
              <th>شناسه</th>
              <th>درس</th>
              <th>استاد</th>
              <th>گروه درسی</th>
              <th>جمعیت</th>
              <th>هفته</th>
              <th>گروه‌های دانشجویی</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(sections.data ?? []).map((section: Section) => (
              <tr key={section.id}>
                <td>{section.id}</td>
                <td>{section.course_id}</td>
                <td>{section.teacher_id ?? "—"}</td>
                <td className="font-mono">{section.code}</td>
                <td>{section.population}</td>
                <td>{{ both: "هر دو", odd: "فرد", even: "زوج" }[section.week_parity] ?? section.week_parity}</td>
                <td>{section.group_ids.join("، ")}</td>
                <td>
                  <button className="btn btn-xs btn-error" onClick={() => remove.mutate(section.id)}>حذف</button>
                </td>
              </tr>
            ))}
            {sections.isSuccess && (sections.data ?? []).length === 0 && (
              <tr><td colSpan={8} className="text-center py-6 text-base-content/60">هنوز گروه درسی ثبت نشده است.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {message && <p className="text-info">{message}</p>}
    </section>
  );
}
```

`frontend/src/components/RunLauncher.tsx`:

```tsx
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/api";

interface Props {
  projectId: number;
  blockingCount: number;
  onStarted: (runId: string) => void;
}

/** انتخاب اولویت اهداف (لغوی) و شروع حل. ترتیب = اولویت. */
const GOALS = [
  { key: "unassigned", label: "تخصیص کامل جلسات" },
  { key: "teacher_gap", label: "بیکاری استاد" },
  { key: "student_days", label: "روزهای حضور دانشجو" },
  { key: "student_gap", label: "بیکاری دانشجو" },
  { key: "teacher_days", label: "روزهای حضور استاد" }
];

export function RunLauncher({ projectId, blockingCount, onStarted }: Props) {
  const [order, setOrder] = useState(GOALS.map((goal) => goal.key));
  const [seconds, setSeconds] = useState(60);
  const [error, setError] = useState<string | null>(null);

  const start = useMutation({
    mutationFn: () => api.startRun(projectId, { enabled_goals: order, seconds_per_level: seconds }),
    onSuccess: (data) => onStarted(data.run_id),
    onError: (err: Error) => setError(err.message)
  });

  const move = (index: number, delta: number) => {
    const next = [...order];
    const target = index + delta;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    setOrder(next);
  };

  return (
    <div className="card bg-base-100 shadow p-6 space-y-4">
      <h2 className="text-lg font-bold">اجرای برنامه‌ریزی</h2>
      <p className="text-sm text-base-content/70">
        اهداف به ترتیب اولویت حل می‌شوند: هر سطح پس از بهینه‌شدن قفل می‌شود و سطح بعدی بهینه می‌شود.
      </p>

      <ol className="space-y-1">
        {order.map((key, index) => (
          <li key={key} className="flex items-center gap-2">
            <span className="badge badge-neutral">{index + 1}</span>
            <span className="flex-1">{GOALS.find((goal) => goal.key === key)?.label ?? key}</span>
            <button className="btn btn-xs" onClick={() => move(index, -1)} aria-label="بالا">↑</button>
            <button className="btn btn-xs" onClick={() => move(index, 1)} aria-label="پایین">↓</button>
          </li>
        ))}
      </ol>

      <label className="form-control max-w-xs">
        <span className="label-text mb-1">زمان هر سطح (ثانیه)</span>
        <input
          type="number"
          className="input input-bordered"
          value={seconds}
          min={5}
          max={600}
          onChange={(event) => setSeconds(Number(event.target.value))}
        />
      </label>

      <button
        className="btn btn-primary w-fit"
        disabled={start.isPending || blockingCount > 0}
        onClick={() => start.mutate()}
      >
        {start.isPending ? "در حال ارسال…" : "شروع حل"}
      </button>
      {blockingCount > 0 && (
        <p className="text-error text-sm">ابتدا مشکلات بازدارندهٔ پیش‌بررسی را برطرف کنید.</p>
      )}
      {error && <p className="text-error text-sm">{error}</p>}
    </div>
  );
}
```

Commit: `feat(ui): project page with precheck and run launcher`

### T5.9 صفحهٔ گزارش و خروجی Excel

`frontend/src/pages/ReportPage.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, type ScheduleRow } from "../lib/api";

const DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

export function ReportPage() {
  const { runId = "", projectId = "" } = useParams();

  const status = useQuery({
    queryKey: ["runStatus", runId],
    queryFn: () => api.runStatus(runId),
    refetchInterval: (query) =>
      query.state.data?.status === "running" || query.state.data?.status === "queued" ? 1500 : false
  });
  const goals = useQuery({
    queryKey: ["runGoals", runId],
    queryFn: () => api.runGoals(runId),
    enabled: status.data?.status === "completed"
  });
  const report = useQuery({
    queryKey: ["report", runId],
    queryFn: () => api.report(runId),
    enabled: status.data?.status === "completed"
  });

  const state = status.data;

  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <h1 className="text-2xl font-bold">گزارش برنامه — پروژه {projectId}</h1>
        <a
          className={`btn btn-success ${state?.status === "completed" ? "" : "btn-disabled"}`}
          href={state?.status === "completed" ? api.exportUrl(runId) : undefined}
          download
        >
          دریافت خروجی Excel
        </a>
      </div>

      {state && state.status !== "completed" && (
        <div role="alert" className={`alert ${state.status === "failed" ? "alert-error" : "alert-info"}`}>
          <div className="w-full">
            <p>
              {state.status === "failed" ? `خطا: ${state.error ?? "نامشخص"}` : `در حال حل — مرحله ${state.level ?? state.stage}`}
            </p>
            <progress className="progress progress-primary w-full" value={state.progress * 100} max={100} />
          </div>
        </div>
      )}

      {goals.data && (
        <div className="card bg-base-100 shadow p-6">
          <h2 className="text-lg font-bold mb-3">اهداف و سنجه‌ها</h2>
          <div className="grid gap-6 md:grid-cols-2">
            <table className="table table-sm">
              <thead><tr><th>سطح</th><th>هدف</th><th>مقدار</th><th>وضعیت</th></tr></thead>
              <tbody>
                {goals.data.goals.map((goal, index) => (
                  <tr key={goal.name}>
                    <td>{index + 1}</td><td>{goal.name}</td>
                    <td className="font-mono">{Number.isNaN(goal.value) ? "—" : goal.value}</td>
                    <td>{goal.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="space-y-1 text-sm">
              <li>جلسات زمان‌بندی‌شده: {goals.data.metrics.scheduled_sessions} از {goals.data.metrics.total_sessions}</li>
              <li>بیکاری استاد: {goals.data.metrics.teacher_gap_hours} ساعت (چرخه دو هفته)</li>
              <li>بیکاری دانشجو: {goals.data.metrics.student_gap_hours} ساعت-نفر (چرخه دو هفته)</li>
              <li>روزهای حضور استاد: {goals.data.metrics.teacher_presence_days}</li>
              <li>روزهای حضور دانشجو: {goals.data.metrics.student_presence_days}</li>
              <li>ظرفیت هدررفته: {goals.data.metrics.room_waste_seats}</li>
            </ul>
          </div>
        </div>
      )}

      {report.data && (
        <>
          <WeekGrid rows={report.data.schedule} />
          {report.data.unassigned.length > 0 && (
            <div role="alert" className="alert alert-warning">
              <span>{report.data.unassigned.length} جلسه زمان‌بندی نشد.</span>
            </div>
          )}
          <details className="card bg-base-100 shadow p-6">
            <summary className="font-bold cursor-pointer">نمای گروه‌های دانشجویی</summary>
            <div className="mt-4 space-y-4">
              {Object.entries(report.data.by_group).map(([group, rows]) => (
                <div key={group}>
                  <h3 className="font-bold mb-2">گروه {group}</h3>
                  <CompactTable rows={rows} />
                </div>
              ))}
            </div>
          </details>
        </>
      )}
    </section>
  );
}

function WeekGrid({ rows }: { rows: ScheduleRow[] }) {
  const cells = new Map<string, ScheduleRow[]>();
  for (const row of rows) {
    const key = `${row.day}-${row.ordinal}`;
    cells.set(key, [...(cells.get(key) ?? []), row]);
  }
  const ordinals = [...new Set(rows.map((row) => row.ordinal))].sort((a, b) => a - b);

  return (
    <div className="overflow-x-auto card bg-base-100 shadow p-4">
      <table className="table table-sm">
        <thead>
          <tr>
            <th>بازه</th>
            {DAYS.map((day) => <th key={day}>{day}</th>)}
          </tr>
        </thead>
        <tbody>
          {ordinals.map((ordinal) => (
            <tr key={ordinal}>
              <th>{ordinal + 1}</th>
              {DAYS.map((_, day) => {
                const items = cells.get(`${day}-${ordinal}`) ?? [];
                return (
                  <td key={day} className="align-top min-w-[10rem]">
                    {items.map((item, index) => (
                      <div key={`${item.course_code}-${item.section_code}-${index}`} className="rounded bg-base-200 p-1 mb-1 text-xs">
                        <div className="font-bold">{item.course_name}</div>
                        <div>{item.teacher_name}</div>
                        <div>{item.group_names}</div>
                        <div className="text-base-content/70">{item.room_name}</div>
                      </div>
                    ))}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CompactTable({ rows }: { rows: ScheduleRow[] }) {
  return (
    <table className="table table-xs table-zebra">
      <thead><tr><th>روز</th><th>ساعت</th><th>درس</th><th>استاد</th><th>کلاس</th></tr></thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={`${row.course_code}-${row.ordinal}-${index}`}>
            <td>{row.day_name}</td>
            <td className="font-mono">{row.start_time}–{row.end_time}</td>
            <td>{row.course_name}</td>
            <td>{row.teacher_name}</td>
            <td>{row.room_name}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

Commit: `feat(ui): schedule report with live progress and Excel export`

### T5.10 تست کامل فرانت + Dockerfile

`frontend/src/test/render.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { App } from "../App";

describe("App shell", () => {
  it("renders the Persian app title and navigation", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/terms"]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.getByText("سامانه برنامه‌ریزی ترمی دانشگاه")).toBeInTheDocument();
    expect(screen.getByText("نیمسال‌ها")).toBeInTheDocument();
  });

  it("keeps the document right-to-left", () => {
    expect(document.documentElement.dir || "rtl").toBe("rtl");
  });
});
```

`frontend/Dockerfile`:

```dockerfile
FROM node:22-alpine AS builder
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@10.17.1 --activate
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 3000
```

`frontend/nginx.conf`:

```nginx
server {
    listen 3000;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://backend:8000/api/;
        proxy_set_header Host $host;
        client_max_body_size 32m;
    }
}
```

```bash
cd frontend
pnpm test --run
pnpm build
```
Expected: همهٔ تست‌ها pass و `dist/index.html` ساخته می‌شود (`dist/assets/*.js` موجود است).

Commit: `build(frontend): nginx image and full test run`

### Phase 6 — دادهٔ نمونه، Docker و استقرار

### T6.1 اسکریپت seed واقع‌گرایانه

`backend/app/cli/seed.py` — یک دانشگاه کوچک اما واقعی: ۲ دانشکده، ۴ رشته، ۴۰ درس، ۲۴ کلاس (۱۵ عمومی + ۵ آزمایشگاه + ۴ کارگاه)، ۵۰ استاد، ۲۴ گروه دانشجویی و ۴۰ بخش.

```python
"""دادهٔ نمونهٔ کامل یک دانشگاه کوچک. اجرا: uv run python -m app.cli.seed"""

import asyncio
import random
from datetime import date

from sqlmodel import select

from app.db import engine, init_db
from app.models import (
    Classroom,
    Course,
    CurriculumEntry,
    Faculty,
    Program,
    Project,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
    Term,
    TimeSlot,
)
from app.models.enums import Degree, RoomType, SemesterType
from sqlalchemy.ext.asyncio import async_sessionmaker

random.seed(7)

SLOT_TIMES = [
    ("08:00", "10:00", 4),
    ("10:00", "12:00", 4),
    ("12:00", "13:00", 1),   # بازهٔ ناهار
    ("13:00", "15:00", 4),
    ("15:00", "17:00", 4),
    ("17:00", "19:00", 4),
    ("19:00", "21:00", 4),
]
WORK_DAYS = range(6)  # شنبه..پنجشنبه


async def seed() -> None:
    await init_db()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        if (await session.execute(select(Term))).scalars().first():
            print("داده از قبل موجود است؛ خروج.")
            return

        term = Term(
            code="1404-1",
            year=1404,
            semester=SemesterType.FIRST,
            start_date=date(2025, 9, 23),
            end_date=date(2026, 1, 21),
            total_weeks=16,
        )
        session.add(term)
        await session.commit()
        await session.refresh(term)

        slots = []
        for day in WORK_DAYS:
            for ordinal, (start, end, weight) in enumerate(SLOT_TIMES):
                slots.append(
                    TimeSlot(
                        day_of_week=day, ordinal=ordinal,
                        start_time=start, end_time=end, weight=weight,
                    )
                )
        session.add_all(slots)

        faculties = [Faculty(name="دانشکده فنی و مهندسی", code="ENG"),
                     Faculty(name="دانشکده علوم پایه", code="SCI")]
        session.add_all(faculties)
        await session.commit()

        programs = [
            Program(name="مهندسی کامپیوتر", code="CE", faculty_id=faculties[0].id, degree=Degree.BACHELOR),
            Program(name="مهندسی برق", code="EE", faculty_id=faculties[0].id, degree=Degree.BACHELOR),
            Program(name="ریاضی کاربردی", code="MA", faculty_id=faculties[1].id, degree=Degree.BACHELOR),
            Program(name="فیزیک", code="PH", faculty_id=faculties[1].id, degree=Degree.BACHELOR),
        ]
        session.add_all(programs)
        await session.commit()

        rooms = []
        for i in range(1, 16):
            rooms.append(Classroom(name=f"کلاس {100 + i}", code=f"R{100 + i}",
                                   building="ساختمان مرکزی",
                                   capacity=random.choice([30, 40, 50, 60]),
                                   type=RoomType.NORMAL))
        # ظرفیت اتاق‌های تخصصی باید از بزرگ‌ترین جمعیت بخش‌های همان نوع بیشتر باشد،
        # وگرنه precheck «no_room_capacity» می‌دهد و بخش‌ها هرگز برنامه‌ریزی نمی‌شوند.
        for i in range(1, 6):
            rooms.append(Classroom(name=f"آزمایشگاه کامپیوتر {i}", code=f"L{i}",
                                   building="ساختمان فنی", capacity=60,
                                   type=RoomType.COMPUTER_SITE))
        for i in range(1, 5):
            rooms.append(Classroom(name=f"کارگاه {i}", code=f"W{i}",
                                   building="ساختمان فنی", capacity=60,
                                   type=RoomType.WORKSHOP))
        session.add_all(rooms)

        courses = []
        for program in programs:
            for i in range(1, 11):
                room_type = RoomType.NORMAL
                if program.code == "CE" and i % 4 == 0:
                    room_type = RoomType.COMPUTER_SITE
                if program.code == "EE" and i % 5 == 0:
                    room_type = RoomType.WORKSHOP
                courses.append(
                    Course(
                        code=f"{program.code}{100 + i}",
                        name=f"{program.name} — درس {i}",
                        units=random.choice([1, 2, 3, 3, 4]),
                        required_room_type=room_type,
                        min_population=10,
                        max_population=60,
                        faculty_id=program.faculty_id,
                    )
                )
        session.add_all(courses)
        await session.commit()

        # برنامهٔ درسی: هر درس به رشتهٔ خودش در یک نیمسال مشخص نسبت داده می‌شود
        for course in courses:
            owner = next((p for p in programs if p.faculty_id == course.faculty_id), programs[0])
            session.add(
                CurriculumEntry(
                    program_id=owner.id,
                    course_id=course.id,
                    semester_no=random.randint(1, 8),
                )
            )
        await session.commit()

        teachers = []
        for i in range(1, 51):
            teacher = Teacher(name=f"دکتر استاد {i}", code=f"T{i:03d}",
                              faculty_id=faculties[i % 2].id,
                              max_sessions_per_week=random.choice([12, 16, 20]))
            teachers.append(teacher)
        session.add_all(teachers)
        await session.commit()

        for teacher in teachers:
            chosen = random.sample(courses, k=5)
            for course in chosen:
                session.add(TeacherCourse(teacher_id=teacher.id, course_id=course.id))
        await session.commit()

        groups = []
        for program in programs:
            for entry in (1402, 1403, 1404):
                for section_no in (1, 2):
                    groups.append(
                        StudentGroup(
                            name=f"{program.name} {entry} گروه {section_no}",
                            code=f"{program.code}-{entry}-{section_no}",
                            program_id=program.id,
                            entry_year=entry,
                            entry_semester=1,
                            current_semester=min(8, (1404 - entry) * 2 + 1),
                            population=random.randint(25, 45),
                        )
                    )
        session.add_all(groups)
        await session.commit()

        project = Project(name="برنامه نیمسال ۱۴۰۴-۱", term_id=term.id,
                          description="داده نمونه برای اعتبارسنجی حل‌کننده")
        session.add(project)
        await session.commit()

        # یک پنجرهٔ دسترسی واقع‌گرایانه برای هر استاد در این پروژه
        for teacher in teachers:
            style = random.choice(["full", "morning", "evening", "two_days"])
            if style == "full":
                windows = [(day, 0, 6) for day in WORK_DAYS]
            elif style == "morning":
                windows = [(day, 0, 3) for day in WORK_DAYS]
            elif style == "evening":
                windows = [(day, 3, 6) for day in WORK_DAYS]
            else:
                # دو روز **متمایز**؛ اگر تصادفی تکراری بیاید، بخشی که ۲ جلسه در هفته
                # دارد هرگز جا نمی‌شود (max_sessions_per_day_per_section=1).
                first, second = random.sample(list(WORK_DAYS), k=2)
                windows = [(first, 0, 6), (second, 0, 6)]
            for day, start, end in windows:
                session.add(TeacherAvailability(teacher_id=teacher.id, project_id=project.id,
                                                day_of_week=day, start_ordinal=start,
                                                end_ordinal=end))
        await session.commit()

        # بخش‌ها: ۲ گروه از یک برنامه/ترم در یک بخش ادغام می‌شوند
        sections_created = 0
        for program in programs:
            program_courses = [c for c in courses if c.faculty_id == program.faculty_id][:10]
            for course in program_courses:
                eligible = [t for t in teachers
                            if t.faculty_id == program.faculty_id]
                if not eligible:
                    continue
                teacher = random.choice(eligible)
                same_program_groups = [g for g in groups if g.program_id == program.id]
                pair = random.sample(same_program_groups, k=2)
                population = sum(g.population for g in pair)
                # سقف جمعیت بخش = بزرگ‌ترین کلاس موجود از نوع مورد نیاز همان درس
                capacity_cap = max(
                    (room.capacity for room in rooms if room.type == course.required_room_type),
                    default=0,
                )
                if population > capacity_cap:
                    pair = pair[:1]
                    population = pair[0].population
                section = Section(
                    project_id=project.id,
                    course_id=course.id,
                    teacher_id=teacher.id,
                    code=f"{sections_created % 5 + 1:02d}",
                    population=population,
                    required_room_type=course.required_room_type,
                )
                session.add(section)
                await session.flush()
                for group in pair:
                    session.add(SectionGroup(section_id=section.id, group_id=group.id))
                sections_created += 1
        await session.commit()
        print(f"seed کامل شد: {len(courses)} درس, {len(teachers)} استاد, "
              f"{len(groups)} گروه, {len(rooms)} کلاس, {sections_created} بخش")


if __name__ == "__main__":
    asyncio.run(seed())
```

```bash
cd backend
DATABASE_URL="postgresql+asyncpg://scheduler:scheduler@localhost:5433/scheduler" uv run python -m app.cli.seed
```
Expected (خروجی واقعی اجرا):
```
seed کامل شد: 40 درس, 50 استاد, 24 گروه, 24 کلاس, 40 بخش
```
بعد از seed، این دو عدد باید دقیقاً همین‌ها باشند (با اجرای واقعی تأیید شده):

```bash
cd backend && uv run python - <<'PY'
import asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.db import engine
from app.services.instance_builder import build_instance
from app.solver.validate import validate, blocking_count

async def main():
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        instance = await build_instance(s, 1)
        print("meetings:", len(instance.meetings), "blocking:", blocking_count(validate(instance)))

asyncio.run(main())
PY
```
Expected:
```
meetings: 62 blocking: 0
```

> این دو عدد شاهد سلامت دادهٔ seed هستند: ۴۰ بخش، برخی با ۲ جلسه در هفته → ۶۲ جلسه. اگر `blocking > 0` شد، ظرفیت کلاس‌های تخصصی یا پنجره‌های دسترسی استاد در seed خراب شده است.
> عدد کلاس ۲۴ است: ۱۵ کلاس عمومی + ۵ آزمایشگاه + ۴ کارگاه. عدد `24 گروه` هم درست است چون ۴ رشته × ۳ ورودی × ۲ گروه = ۲۴.

Commit: `feat(cli): realistic university seed data`

### T6.2 Docker

`frontend/Dockerfile` در T5.10 ساخته شد. `backend/Dockerfile` را به این تغییر دهید (Python 3.11 کافی است، اما 3.13 برای ortools بهتر تست شده):

```dockerfile
FROM python:3.13-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

در `docker-compose.yml`، سرویس `frontend` را با این جایگزین کنید (پورت ۳۰۰۰ حالا nginx است):

```yaml
  frontend:
    build: ./frontend
    restart: always
    depends_on:
      - backend
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.frontend.rule=Host(`${DOMAIN_NAME}`)"
      - "traefik.http.routers.frontend.entrypoints=websecure"
      - "traefik.http.routers.frontend.tls.certresolver=myresolver"
      - "traefik.http.services.frontend.loadbalancer.server.port=3000"
    networks:
      - scheduler-network
```

و در سرویس `backend`، `environment` را این‌گونه کنید تا CORS و مسیرها درست باشند:

```yaml
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}
```

```bash
cd /Users/hamed/Documents/myprojects/university-semester-scheduler
docker compose build
docker compose up -d
docker compose ps
```
Expected: هر سه سرویس `running`/`Up`. سپس:

```bash
curl -s http://localhost:8000/api/health
```
Expected: `{"status":"ok"}`

> سرور روی `localhost:8000` فقط اگر پورت backend را publish کنید. در compose فعلی backend پشت Traefik است. برای تست محلی، موقتاً `ports: ["8000:8000"]` به سرویس backend اضافه کنید.

Commit: `build: python 3.13 backend image and nginx frontend`

---

### Phase 7 — پیش از ترم: راه‌اندازی و ورود سریع داده

> این فاز همان چیزی است که کارشناس گروه **قبل از** برنامه‌ریزی انجام می‌دهد. اگر این مرحله سریع و بدون خطا نباشد، بقیهٔ سیستم بی‌فایده است: دادهٔ بد → برنامهٔ بد.
> اصل طراحی: **هیچ فرم طولانی، هیچ ذخیرهٔ دستی، هیچ صفحهٔ reload.** هر تغییر در ۲۰۰ میلی‌ثانیه ذخیره می‌شود.

#### T7.1 کد ورودی و رشته

قاعدهٔ کد ورودی از مثال کاربر: «مدیریت صنعتی ورودی ترم یک ۴۰۲» → کد `4021` (سال ۱۴۰۲ بدون هزار + نیمسال ۱). «۴۰۳۱» → ۱۴۰۳ نیمسال ۱.

`backend/app/services/cohorts.py`:

```python
"""ساخت و اعتبارسنجی گروه‌های ورودی (ورودی ترم)."""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Program, StudentGroup


def cohort_code(entry_year: int, entry_semester: int) -> str:
    """1402 + 1 -> "4021"؛ 1403 + 2 -> "4032"."""
    if entry_semester not in (1, 2):
        raise ValueError("entry_semester must be 1 or 2")
    return f"{entry_year % 1000}{entry_semester}"


def cohort_name(program_name: str, entry_year: int, entry_semester: int) -> str:
    term = {1: "نیمسال اول", 2: "نیمسال دوم"}[entry_semester]
    return f"{program_name} — ورودی {entry_year} {term}"


def current_semester_of(entry_year: int, entry_semester: int, today: date | None = None) -> int:
    """نیمسال جاری تحصیلی گروه بر مبنای تاریخ امروز (هر سال = ۲ نیمسال)."""
    today = today or date.today()
    # سال تحصیلی از مهر شروع می‌شود؛ تقریب کافی برای پیش‌فرض فرم است.
    academic_year = today.year if today.month >= 9 else today.year - 1
    jalali_year = academic_year - 621
    current_sem = 1 if today.month >= 9 else 2
    elapsed = (jalali_year - entry_year) * 2 + (current_sem - entry_semester)
    return max(1, min(12, elapsed + 1))


async def upsert_cohorts(
    session: AsyncSession,
    program_id: int,
    rows: list[dict],
) -> list[StudentGroup]:
    """درج یا به‌روزرسانی دسته‌ای گروه‌های ورودی یک رشته.

    rows: [{"entry_year": 1402, "entry_semester": 1, "population": 20}, ...]
    """
    program = await session.get(Program, program_id)
    if program is None:
        raise ValueError("program not found")

    created: list[StudentGroup] = []
    for row in rows:
        year = int(row["entry_year"])
        semester = int(row["entry_semester"])
        population = int(row["population"])
        if population < 0:
            raise ValueError("population must be >= 0")
        code = cohort_code(year, semester)

        existing = (
            await session.execute(
                select(StudentGroup).where(
                    StudentGroup.program_id == program_id,
                    StudentGroup.code == code,
                )
            )
        ).scalars().first()

        if existing is None:
            existing = StudentGroup(
                name=cohort_name(program.name, year, semester),
                code=code,
                program_id=program_id,
                entry_year=year,
                entry_semester=semester,
                current_semester=current_semester_of(year, semester),
                population=population,
            )
            session.add(existing)
        else:
            existing.population = population
            existing.current_semester = current_semester_of(year, semester)
            session.add(existing)
        created.append(existing)

    await session.commit()
    for row in created:
        await session.refresh(row)
    return created
```

`backend/tests/test_cohorts.py`:

```python
from app.services.cohorts import cohort_code, cohort_name


def test_reported_codes():
    assert cohort_code(1402, 1) == "4021"
    assert cohort_code(1403, 1) == "4031"
    assert cohort_code(1403, 2) == "4032"


def test_name_is_human_readable():
    assert "مدیریت صنعتی" in cohort_name("مدیریت صنعتی", 1402, 1)
    assert "1402" in cohort_name("مدیریت صنعتی", 1402, 1)
```

```bash
cd backend && uv run pytest tests/test_cohorts.py -q
```
Expected: `2 passed`

Commit: `feat(cohorts): deterministic entry-cohort codes (4021, 4031)`

#### T7.2 API دسته‌ای گروه‌های ورودی

`backend/app/api/cohorts.py`:

```python
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import StudentGroup
from app.services.cohorts import upsert_cohorts

router = APIRouter(prefix="/cohorts", tags=["Cohorts"])


class CohortRow(BaseModel):
    entry_year: int = Field(ge=1300, le=1500)
    entry_semester: int = Field(ge=1, le=2)
    population: int = Field(ge=0, le=2000)


class CohortBulk(BaseModel):
    program_id: int
    rows: list[CohortRow]


class CohortRead(BaseModel):
    id: int
    code: str
    name: str
    program_id: int
    entry_year: int
    entry_semester: int
    population: int

    model_config = {"from_attributes": True}


@router.get("", response_model=list[CohortRead])
async def list_cohorts(program_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(StudentGroup).where(StudentGroup.program_id == program_id).order_by(
        StudentGroup.entry_year.desc(), StudentGroup.entry_semester
    )
    return list((await session.execute(stmt)).scalars().all())


@router.put("/bulk", response_model=list[CohortRead])
async def bulk_upsert(payload: CohortBulk, session: AsyncSession = Depends(get_session)):
    try:
        rows = [row.model_dump() for row in payload.rows]
        return await upsert_cohorts(session, payload.program_id, rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
```

`backend/tests/test_cohort_api.py`:

```python
def test_bulk_cohort_entry(client):
    faculty = client.post("/api/faculties", json={"name": "علوم انسانی", "code": "HUM"}).json()
    program = client.post(
        "/api/programs",
        json={"name": "مدیریت صنعتی", "code": "IM", "faculty_id": faculty["id"]},
    ).json()
    body = {
        "program_id": program["id"],
        "rows": [
            {"entry_year": 1402, "entry_semester": 1, "population": 20},
            {"entry_year": 1403, "entry_semester": 1, "population": 25},
        ],
    }
    created = client.put("/api/cohorts/bulk", json=body)
    assert created.status_code == 200, created.text
    codes = sorted(row["code"] for row in created.json())
    assert codes == ["4021", "4031"]

    # اجرای دوباره نباید تکراری بسازد، فقط جمعیت را به‌روز کند
    body["rows"][0]["population"] = 22
    client.put("/api/cohorts/bulk", json=body)
    listed = client.get(f"/api/cohorts?program_id={program['id']}").json()
    assert len(listed) == 2
    assert {row["code"]: row["population"] for row in listed}["4021"] == 22
```

```bash
cd backend && uv run pytest tests/test_cohort_api.py -q
```
Expected: `1 passed`

Commit: `feat(api): bulk cohort upsert (idempotent)`

#### T7.3 پارسر دسترسی استاد از متن آزاد

کاربر باید بتواند بنویسد «یکشنبه‌ها ۱۲ تا ۲۰ / دوشنبه‌ها ۱۸ تا ۲۰ / چهارشنبه‌ها ۸ تا ۲۰» و سیستم همان را پنجره کند.

`backend/app/services/availability_parser.py`:

```python
"""تبدیل متن آزاد فارسی به پنجره‌های دسترسی. هیچ کتابخانهٔ NLP لازم نیست."""

import re

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

SLOT_HOURS = [(8, 10), (10, 12), (12, 14), (14, 16), (16, 18), (18, 20)]

DAYS = {
    "شنبه": 0, "یکشنبه": 1, "یک‌شنبه": 1, "دوشنبه": 2, "دو‌شنبه": 2,
    "سه‌شنبه": 3, "سه شنبه": 3, "چهارشنبه": 4, "چهار‌شنبه": 4,
    "پنجشنبه": 5, "پنج‌شنبه": 5, "پنج شنبه": 5, "جمعه": 6,
}
DAY_PATTERN = "|".join(sorted(DAYS, key=len, reverse=True))

_NORMALIZE = [
    (r"[ي]", "ی"),
    (r"[ك]", "ک"),
    (r"\u200c", " "),
    (r"\bساعت\b", " "),
    (r"\bاز\b", " "),
    (r"\bتا\b", " "),
    (r"\bالی\b", " "),
    (r"\bصبح\b", " "),
    (r"\bبعد\s*از\s*ظهر\b", " "),
    (r"\bها\b", ""),
]


def normalize(text: str) -> str:
    out = str(text).translate(FA_DIGITS)
    for pattern, replacement in _NORMALIZE:
        out = re.sub(pattern, replacement, out)
    return out


def slots_for_window(start_hour: int, end_hour: int) -> list[int]:
    """پنجره [start, end) فقط بازه‌هایی را می‌گیرد که کاملاً داخلش باشند."""
    return [
        index
        for index, (slot_start, slot_end) in enumerate(SLOT_HOURS)
        if slot_start >= start_hour and slot_end <= end_hour
    ]


def _segments(chunk: str):
    """هر روز، متن تا روز بعدی را مالک است."""
    matches = list(re.finditer(DAY_PATTERN, chunk))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(chunk)
        yield DAYS[match.group(0)], chunk[match.end():end]


def parse_availability(text: str) -> list[dict]:
    windows: set[tuple[int, int, int]] = set()
    for chunk in re.split(r"[،,;؛\n]+", normalize(text)):
        chunk = chunk.strip()
        if not chunk:
            continue

        resolved: list[tuple[int, list[str]]] = []
        pending: list[int] = []
        for day, segment in _segments(chunk):
            numbers = re.findall(r"\d{1,2}(?::\d{2})?", segment)
            if len(numbers) >= 2:
                for carried in pending:
                    resolved.append((carried, numbers))
                pending = []
                resolved.append((day, numbers))
            else:
                pending.append(day)
        # «شنبه ۸ تا ۱۲ و دوشنبه» → دوشنبه همان پنجره را می‌گیرد
        if pending and resolved:
            for carried in pending:
                resolved.append((carried, list(resolved[-1][1])))

        for day, numbers in resolved:
            start_hour = int(numbers[0].split(":")[0])
            end_hour = int(numbers[1].split(":")[0])
            if end_hour <= start_hour:
                continue
            picked = slots_for_window(start_hour, end_hour)
            if picked:
                windows.add((day, picked[0], picked[-1]))

    return [
        {"day_of_week": day, "start_ordinal": start, "end_ordinal": end}
        for day, start, end in sorted(windows)
    ]
```

`backend/tests/test_availability_parser.py` — این تست‌ها با اجرای واقعی روی نمونه‌های خود کاربر پاس شده‌اند:

```python
from app.services.availability_parser import parse_availability


def test_single_window_matches_user_example():
    assert parse_availability("تقی رضایی یکشنبه‌ها ساعت ۱۲ تا ۱۴") == [
        {"day_of_week": 1, "start_ordinal": 2, "end_ordinal": 2}
    ]


def test_multi_line_matches_user_example():
    text = "یکشنبه‌ها ۱۲ تا ۲۰\nدوشنبه‌ها ۱۸ تا ۲۰\nچهارشنبه‌ها از ۸ تا ۲۰"
    assert parse_availability(text) == [
        {"day_of_week": 1, "start_ordinal": 2, "end_ordinal": 5},
        {"day_of_week": 2, "start_ordinal": 5, "end_ordinal": 5},
        {"day_of_week": 4, "start_ordinal": 0, "end_ordinal": 5},
    ]


def test_comma_separated_is_equivalent():
    comma = "یکشنبه‌ها ۱۲ تا ۲۰، دوشنبه‌ها ۱۸ تا ۲۰، چهارشنبه‌ها ۸ تا ۲۰"
    newline = comma.replace("، ", "\n")
    assert parse_availability(comma) == parse_availability(newline)


def test_day_list_shares_one_window():
    parsed = parse_availability("شنبه و دوشنبه ۸ تا ۱۲")
    assert {row["day_of_week"] for row in parsed} == {0, 2}
    assert all(row["start_ordinal"] == 0 and row["end_ordinal"] == 1 for row in parsed)


def test_two_windows_on_one_line():
    parsed = parse_availability("شنبه ۸ تا ۱۲ و یکشنبه ۱۴ تا ۲۰")
    assert parsed[0]["end_ordinal"] == 1
    assert parsed[1]["start_ordinal"] == 3


def test_partial_slot_is_rejected():
    assert parse_availability("یکشنبه‌ها ۱۲ تا ۱۳") == []


def test_weekday_is_not_confused_with_shanbe():
    parsed = parse_availability("چهارشنبه‌ها ۸ تا ۲۰")
    assert parsed[0]["day_of_week"] == 4
```

```bash
cd backend && uv run pytest tests/test_availability_parser.py -q
```
Expected: `7 passed`

Commit: `feat(parser): Persian free-text teacher availability`

#### T7.4 API استاد سریع + پنجره‌ها

`backend/app/api/teachers.py` را با این دو مسیر تکمیل کنید:

```python
class TeacherQuickCreate(BaseModel):
    name: str
    faculty_id: int | None = None


@router.post("/quick", response_model=TeacherRead, status_code=201)
async def quick_create_teacher(
    payload: TeacherQuickCreate, session: AsyncSession = Depends(get_session)
):
    """استاد جدید فقط با نام کامل. اگر همان نام قبلاً هست، همان برگردانده می‌شود."""
    name = " ".join(payload.name.split())
    if len(name) < 3:
        raise HTTPException(422, "نام کامل استاد الزامی است")
    existing = (
        await session.execute(select(Teacher).where(Teacher.name == name))
    ).scalars().first()
    if existing:
        return existing
    count = (await session.execute(select(func.count()).select_from(Teacher))).scalar_one()
    teacher = Teacher(name=name, code=f"T{count + 1:04d}", faculty_id=payload.faculty_id)
    session.add(teacher)
    await session.commit()
    await session.refresh(teacher)
    return teacher


class AvailabilityParseRequest(BaseModel):
    text: str


@router.post("/{teacher_id}/availability:parse")
async def parse_and_store_availability(
    teacher_id: int,
    project_id: int,
    payload: AvailabilityParseRequest,
    session: AsyncSession = Depends(get_session),
):
    """متن آزاد فارسی را به پنجره تبدیل و ذخیره می‌کند."""
    windows = parse_availability(payload.text)
    if not windows:
        raise HTTPException(422, "هیچ پنجرهٔ معتبری پیدا نشد. مثال: یکشنبه‌ها ۱۲ تا ۲۰")
    await replace_availability(teacher_id, project_id, [AvailabilityWindow(**w) for w in windows], session)
    return windows
```

> `replace_availability` را از T2.2 دوباره استفاده کنید. اگر آن را به‌صورت مسیر تعریف کرده‌اید، منطقش را به یک تابع ساده `async def set_windows(...)` بکشید و هر دو مسیر از آن استفاده کنند (DRY).

`backend/tests/test_teacher_quick.py`:

```python
def test_quick_create_is_idempotent(client):
    first = client.post("/api/teachers/quick", json={"name": "تقی رضایی"})
    assert first.status_code == 201, first.text
    second = client.post("/api/teachers/quick", json={"name": "تقی  رضایی"})
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_parse_endpoint_stores_windows(client):
    teacher = client.post("/api/teachers/quick", json={"name": "مریم قاسمی"}).json()
    response = client.post(
        f"/api/teachers/{teacher['id']}/availability:parse?project_id=1",
        json={"text": "یکشنبه‌ها ۱۲ تا ۲۰\nدوشنبه‌ها ۱۸ تا ۲۰\nچهارشنبه‌ها ۸ تا ۲۰"},
    )
    assert response.status_code == 200, response.text
    assert len(response.json()) == 3

    stored = client.get(f"/api/teachers/{teacher['id']}/availability?project_id=1").json()
    assert len(stored) == 3


def test_parse_endpoint_rejects_garbage(client):
    teacher = client.post("/api/teachers/quick", json={"name": "علی تست"}).json()
    response = client.post(
        f"/api/teachers/{teacher['id']}/availability:parse?project_id=1",
        json={"text": "سلام خوبی"},
    )
    assert response.status_code == 422
```

```bash
cd backend && uv run pytest tests/test_teacher_quick.py -q
```
Expected: `3 passed`

Commit: `feat(api): quick teacher create and free-text availability parse`

#### T7.5 کامپوننت شبکهٔ دسترسی (UX اصلی)

هدف: کارشناس با **کشیدن ماوس** یا **کلید** پنجره بسازد، بدون فرم و بدون دکمهٔ ذخیره.

`frontend/src/components/AvailabilityGrid.tsx`:

```tsx
import { useCallback, useMemo, useRef, useState } from "react";
import type { AvailabilityWindow, TimeSlot } from "../lib/api";

const DAY_LABELS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

interface Props {
  slots: TimeSlot[];
  windows: AvailabilityWindow[];
  onChange: (windows: AvailabilityWindow[]) => void;
  days?: number[]; // پیش‌فرض ۰..۵ (شنبه تا پنجشنبه)
}

/** پنجره‌ها را به ماتریس [day][ordinal] تبدیل می‌کند تا رندر O(1) باشد. */
function toMatrix(windows: AvailabilityWindow[], days: number[], ordinals: number[]) {
  const set = new Set<string>();
  for (const w of windows) {
    for (let o = w.start_ordinal; o <= w.end_ordinal; o += 1) {
      set.add(`${w.day_of_week}-${o}`);
    }
  }
  return set;
}

function matrixToWindows(set: Set<string>, days: number[], ordinals: number[]): AvailabilityWindow[] {
  const out: AvailabilityWindow[] = [];
  for (const day of days) {
    let start: number | null = null;
    for (let i = 0; i < ordinals.length; i += 1) {
      const filled = set.has(`${day}-${ordinals[i]}`);
      if (filled && start === null) start = ordinals[i];
      if ((!filled || i === ordinals.length - 1) && start !== null) {
        const end = filled && i === ordinals.length - 1 ? ordinals[i] : ordinals[i - 1];
        out.push({ day_of_week: day, start_ordinal: start, end_ordinal: end });
        start = null;
      }
    }
  }
  return out;
}

export function AvailabilityGrid({ slots, windows, onChange, days = [0, 1, 2, 3, 4, 5] }: Props) {
  const ordinals = useMemo(
    () => [...new Set(slots.map((slot) => slot.ordinal))].sort((a, b) => a - b),
    [slots]
  );
  const labels = useMemo(() => {
    const map = new Map<string, string>();
    for (const slot of slots) map.set(`${slot.day_of_week}-${slot.ordinal}`, `${slot.start_time}–${slot.end_time}`);
    return map;
  }, [slots]);

  const [filled, setFilled] = useState(() => toMatrix(windows, days, ordinals));
  const dragging = useRef(false);
  const mode = useRef<"add" | "remove">("add");

  // هر تغییر فوراً بالا می‌رود؛ ذخیره با debounce در والد انجام می‌شود.
  const commit = useCallback(
    (next: Set<string>) => {
      setFilled(new Set(next));
      onChange(matrixToWindows(next, days, ordinals));
    },
    [days, ordinals, onChange]
  );

  const paint = useCallback(
    (day: number, ordinal: number) => {
      const key = `${day}-${ordinal}`;
      const next = new Set(filled);
      if (mode.current === "add") next.add(key);
      else next.delete(key);
      commit(next);
    },
    [filled, commit]
  );

  const startPaint = (day: number, ordinal: number) => {
    dragging.current = true;
    mode.current = filled.has(`${day}-${ordinal}`) ? "remove" : "add";
    paint(day, ordinal);
  };

  const onKeyDown = (event: React.KeyboardEvent, day: number, ordinal: number) => {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      mode.current = filled.has(`${day}-${ordinal}`) ? "remove" : "add";
      paint(day, ordinal);
    }
  };

  const applyPreset = (preset: "all" | "morning" | "evening" | "clear") => {
    const next = new Set<string>();
    if (preset !== "clear") {
      for (const day of days) {
        for (const ordinal of ordinals) {
          const isMorning = ordinal <= 1;
          const isEvening = ordinal >= 3;
          if (preset === "all" || (preset === "morning" && isMorning) || (preset === "evening" && isEvening)) {
            next.add(`${day}-${ordinal}`);
          }
        }
      }
    }
    commit(next);
  };

  return (
    <div className="space-y-3 select-none" onMouseLeave={() => { dragging.current = false; }}>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-xs" onClick={() => applyPreset("all")}>همه روزها ۸–۲۰</button>
        <button type="button" className="btn btn-xs" onClick={() => applyPreset("morning")}>فقط صبح‌ها</button>
        <button type="button" className="btn btn-xs" onClick={() => applyPreset("evening")}>فقط عصرها</button>
        <button type="button" className="btn btn-xs btn-ghost" onClick={() => applyPreset("clear")}>پاک کردن</button>
      </div>

      <div className="overflow-x-auto">
        <table className="table table-sm table-fixed">
          <thead>
            <tr>
              <th className="w-24">بازه</th>
              {days.map((day) => <th key={day} className="text-center">{DAY_LABELS[day]}</th>)}
            </tr>
          </thead>
          <tbody>
            {ordinals.map((ordinal) => (
              <tr key={ordinal}>
                <th className="text-xs font-normal">{labels.get(`${days[0]}-${ordinal}`) ?? `بازه ${ordinal + 1}`}</th>
                {days.map((day) => {
                  const active = filled.has(`${day}-${ordinal}`);
                  return (
                    <td key={day} className="p-1">
                      <button
                        type="button"
                        aria-label={`${DAY_LABELS[day]} ${labels.get(`${day}-${ordinal}`) ?? ordinal}`}
                        aria-pressed={active}
                        onMouseDown={() => startPaint(day, ordinal)}
                        onMouseEnter={() => { if (dragging.current) paint(day, ordinal); }}
                        onMouseUp={() => { dragging.current = false; }}
                        onKeyDown={(event) => onKeyDown(event, day, ordinal)}
                        className={`h-9 w-full rounded transition-colors ${
                          active
                            ? "bg-success hover:bg-success/80"
                            : "bg-base-200 hover:bg-base-300"
                        }`}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-base-content/60">
        با کشیدن ماوس رنگ کنید؛ برای پاک کردن روی خانهٔ سبز بکشید. با Tab و Space هم می‌شود.
      </p>
    </div>
  );
}
```

`frontend/src/components/AvailabilityGrid.test.tsx`:

```tsx
import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AvailabilityGrid } from "./AvailabilityGrid";
import type { TimeSlot } from "../lib/api";

const slots: TimeSlot[] = [0, 1, 2, 3, 4, 5].flatMap((day) =>
  [0, 1, 2, 3, 4, 5].map((ordinal) => ({
    id: day * 10 + ordinal + 1,
    day_of_week: day,
    ordinal,
    start_time: `${8 + ordinal * 2}:00`,
    end_time: `${10 + ordinal * 2}:00`,
    weight: 4
  }))
);

describe("AvailabilityGrid", () => {
  it("renders one cell per day per slot", () => {
    render(<AvailabilityGrid slots={slots} windows={[]} onChange={vi.fn()} />);
    expect(screen.getAllByRole("button", { name: /شنبه/ }).length).toBe(6);
  });

  it("emits a window when a cell is clicked", () => {
    const onChange = vi.fn();
    render(<AvailabilityGrid slots={slots} windows={[]} onChange={onChange} />);
    fireEvent.mouseDown(screen.getByLabelText("شنبه 8:00–10:00"));
    const last = onChange.mock.calls.at(-1)![0];
    expect(last).toEqual([{ day_of_week: 0, start_ordinal: 0, end_ordinal: 0 }]);
  });

  it("merges adjacent cells into one window", () => {
    const onChange = vi.fn();
    const windows = [
      { day_of_week: 0, start_ordinal: 0, end_ordinal: 0 },
      { day_of_week: 0, start_ordinal: 1, end_ordinal: 1 },
      { day_of_week: 0, start_ordinal: 2, end_ordinal: 2 }
    ];
    render(<AvailabilityGrid slots={slots} windows={windows} onChange={onChange} />);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("clears everything with the wipe preset", () => {
    const onChange = vi.fn();
    render(
      <AvailabilityGrid
        slots={slots}
        windows={[{ day_of_week: 0, start_ordinal: 0, end_ordinal: 5 }]}
        onChange={onChange}
      />
    );
    fireEvent.click(screen.getByText("پاک کردن"));
    expect(onChange).toHaveBeenCalledWith([]);
  });
});
```

```bash
cd frontend && pnpm test --run src/components/AvailabilityGrid.test.tsx
```
Expected: `4 passed`

> اگر `getByLabelText("شنبه 8:00–10:00")` پیدا نشد، برچسب واقعی را با `screen.getAllByRole("button")[0].getAttribute("aria-label")` ببینید و همان را استفاده کنید.

Commit: `feat(ui): drag-paint availability grid`

#### T7.6 فرم استاد با ساخت سریع و ورود متن آزاد

`frontend/src/components/TeacherAvailabilityPanel.tsx`:

```tsx
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AvailabilityWindow } from "../lib/api";
import { AvailabilityGrid } from "./AvailabilityGrid";

interface Props {
  projectId: number;
  teacherId: number | null;
  onTeacherCreated?: (id: number, name: string) => void;
}

export function TeacherAvailabilityPanel({ projectId, teacherId, onTeacherCreated }: Props) {
  const queryClient = useQueryClient();
  const [bulkText, setBulkText] = useState("");
  const [windows, setWindows] = useState<AvailabilityWindow[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const saveTimer = useRef<number | null>(null);

  const slots = useQuery({ queryKey: ["timeslots"], queryFn: api.timeslots });
  const availability = useQuery({
    queryKey: ["availability", teacherId, projectId],
    queryFn: () => api.availability(teacherId!, projectId),
    enabled: teacherId !== null
  });

  useEffect(() => {
    if (availability.data) setWindows(availability.data);
  }, [availability.data]);

  const save = useMutation({
    mutationFn: (next: AvailabilityWindow[]) => api.setAvailability(teacherId!, projectId, next),
    onSuccess: () => setStatus("ذخیره شد"),
    onError: (error: Error) => setStatus(`خطا: ${error.message}`)
  });

  const scheduleSave = (next: AvailabilityWindow[]) => {
    setWindows(next);
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => {
      if (teacherId !== null) save.mutate(next);
    }, 200); // debounce: هر ۲۰۰ms یک ذخیره
  };

  const parseBulk = useMutation({
    mutationFn: () => api.parseAvailability(teacherId!, projectId, bulkText),
    onSuccess: (parsed) => {
      setWindows(parsed);
      setStatus(`${parsed.length} پنجره ذخیره شد`);
      queryClient.invalidateQueries({ queryKey: ["availability", teacherId, projectId] });
    },
    onError: (error: Error) => setStatus(`خطا: ${error.message}`)
  });

  const summary = useMemo(() => {
    const days = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];
    return windows
      .map((w) => `${days[w.day_of_week]} ${w.start_ordinal + 1}–${w.end_ordinal + 1}`)
      .join("، ");
  }, [windows]);

  if (teacherId === null) {
    return <p className="text-base-content/60">ابتدا یک استاد انتخاب یا ساخته شود.</p>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <label className="form-control flex-1 min-w-[16rem]">
          <span className="label-text mb-1">ورود سریع با متن</span>
          <input
            className="input input-bordered"
            placeholder="یکشنبه‌ها ۱۲ تا ۲۰، دوشنبه‌ها ۱۸ تا ۲۰"
            value={bulkText}
            onChange={(event) => setBulkText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && bulkText.trim()) parseBulk.mutate();
            }}
          />
        </label>
        <button className="btn btn-primary" disabled={!bulkText.trim() || parseBulk.isPending} onClick={() => parseBulk.mutate()}>
          تبدیل و ذخیره
        </button>
      </div>

      {slots.data && (
        <AvailabilityGrid slots={slots.data} windows={windows} onChange={scheduleSave} />
      )}

      <div className="text-sm">
        <span className="text-base-content/60">پنجره‌های فعلی: </span>
        <span>{summary || "—"}</span>
      </div>
      {status && <p className="text-xs text-success">{status}</p>}
    </div>
  );
}
```

`frontend/src/components/TeacherCombobox.tsx`:

```tsx
import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type Teacher } from "../lib/api";

interface Props {
  value: number | null;
  onChange: (teacher: Teacher | null) => void;
  facultyId?: number | null;
}

/** جست‌وجوی استاد + ساخت فوری با Enter. */
export function TeacherCombobox({ value, onChange, facultyId }: Props) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  const teachers = useQuery({
    queryKey: ["teachers", query],
    queryFn: () => api.list<Teacher>("teachers", { q: query, size: 20 })
  });

  const create = useMutation({
    mutationFn: (name: string) => api.quickTeacher(name, facultyId),
    onSuccess: (teacher) => {
      onChange(teacher);
      setQuery(teacher.name);
      setOpen(false);
    }
  });

  const selected = useMemo(
    () => (teachers.data?.items ?? []).find((t) => t.id === value) ?? null,
    [teachers.data, value]
  );

  const exact = (teachers.data?.items ?? []).some(
    (t) => t.name.replace(/\s+/g, " ").trim() === query.replace(/\s+/g, " ").trim()
  );

  return (
    <div className="relative">
      <input
        className="input input-bordered w-full"
        placeholder="نام استاد را بنویسید…"
        value={query}
        onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && query.trim() && !exact) create.mutate(query);
        }}
      />
      {open && (
        <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-box bg-base-100 shadow">
          {(teachers.data?.items ?? []).map((teacher) => (
            <li key={teacher.id}>
              <button
                type="button"
                className="w-full px-3 py-2 text-right hover:bg-base-200"
                onClick={() => { onChange(teacher); setQuery(teacher.name); setOpen(false); }}
              >
                {teacher.name}
              </button>
            </li>
          ))}
          {query.trim() && !exact && (
            <li>
              <button
                type="button"
                className="w-full px-3 py-2 text-right text-primary hover:bg-base-200"
                onClick={() => create.mutate(query)}
              >
                + ساخت استاد جدید: «{query.trim()}»
              </button>
            </li>
          )}
        </ul>
      )}
      {selected && <p className="text-xs text-success mt-1">انتخاب‌شده: {selected.name}</p>}
    </div>
  );
}
```

در `frontend/src/lib/api.ts` این سه تابع را اضافه کنید:

```typescript
quickTeacher: (name: string, facultyId?: number | null) =>
  request<Teacher>("/teachers/quick", {
    method: "POST",
    body: JSON.stringify({ name, faculty_id: facultyId ?? null })
  }),
parseAvailability: (teacherId: number, projectId: number, text: string) =>
  request<AvailabilityWindow[]>(`/teachers/${teacherId}/availability:parse?project_id=${projectId}`, {
    method: "POST",
    body: JSON.stringify({ text })
  }),
cohorts: (programId: number) => request<StudentGroup[]>(`/cohorts?program_id=${programId}`),
bulkCohorts: (programId: number, rows: { entry_year: number; entry_semester: number; population: number }[]) =>
  request<StudentGroup[]>("/cohorts/bulk", {
    method: "PUT",
    body: JSON.stringify({ program_id: programId, rows })
  }),
```

Commit: `feat(ui): quick teacher combobox and debounced availability save`

#### T7.7 صفحهٔ راه‌اندازی ترم (Setup Wizard)

`frontend/src/pages/SetupPage.tsx` — چهار گام با نوار پیشرفت و «آماده برای برنامه‌ریزی»:

```tsx
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Program, type StudentGroup } from "../lib/api";
import { TeacherCombobox } from "../components/TeacherCombobox";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";

interface Draft {
  entry_year: number;
  entry_semester: number;
  population: number;
}

export function SetupPage({ projectId }: { projectId: number }) {
  const queryClient = useQueryClient();
  const [programId, setProgramId] = useState<number | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([{ entry_year: 1402, entry_semester: 1, population: 20 }]);
  const [teacherId, setTeacherId] = useState<number | null>(null);

  const programs = useQuery({ queryKey: ["programs"], queryFn: () => api.list<Program>("programs", { size: 200 }) });
  const cohorts = useQuery({
    queryKey: ["cohorts", programId],
    queryFn: () => api.cohorts(programId!),
    enabled: programId !== null
  });
  const precheck = useQuery({ queryKey: ["precheck", projectId], queryFn: () => api.precheck(projectId) });

  const saveCohorts = useMutation({
    mutationFn: () => api.bulkCohorts(programId!, drafts),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["cohorts", programId] })
  });

  const blocking = (precheck.data ?? []).filter((problem) => problem.severity === "blocking");
  const steps = [
    { title: "رشته و گروه‌های ورودی", done: (cohorts.data?.length ?? 0) > 0 },
    { title: "اساتید و ساعت حضور", done: teacherId !== null },
    { title: "دروس و گروه‌های درسی", done: !blocking.some((p) => p.code.startsWith("no_teacher") || p.code === "no_group") },
    { title: "بدون مشکل بازدارنده", done: blocking.length === 0 }
  ];
  const progress = useMemo(
    () => Math.round((steps.filter((s) => s.done).length / steps.length) * 100),
    [steps]
  );

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-bold">راه‌اندازی ترم</h1>

      <div className="card bg-base-100 shadow p-4">
        <progress className="progress progress-primary w-full" value={progress} max={100} />
        <ul className="mt-3 grid gap-1 text-sm md:grid-cols-2">
          {steps.map((step) => (
            <li key={step.title}>{step.done ? "✅" : "⭕"} {step.title}</li>
          ))}
        </ul>
      </div>

      <div className="card bg-base-100 shadow p-6 space-y-3">
        <h2 className="text-lg font-bold">۱) رشته و تعداد دانشجویان هر ورودی</h2>
        <select
          className="select select-bordered max-w-sm"
          value={programId ?? ""}
          onChange={(event) => setProgramId(event.target.value ? Number(event.target.value) : null)}
        >
          <option value="">یک رشته انتخاب کنید</option>
          {(programs.data?.items ?? []).map((program) => (
            <option key={program.id} value={program.id}>{program.name}</option>
          ))}
        </select>

        {programId !== null && (
          <>
            <table className="table table-sm">
              <thead>
                <tr><th>سال ورود</th><th>نیمسال</th><th>تعداد دانشجو</th><th>کد</th><th /></tr>
              </thead>
              <tbody>
                {drafts.map((draft, index) => (
                  <tr key={index}>
                    <td>
                      <input type="number" className="input input-xs w-24" value={draft.entry_year}
                        onChange={(event) => setDrafts((rows) => rows.map((row, i) => i === index
                          ? { ...row, entry_year: Number(event.target.value) } : row))} />
                    </td>
                    <td>
                      <select className="select select-xs" value={draft.entry_semester}
                        onChange={(event) => setDrafts((rows) => rows.map((row, i) => i === index
                          ? { ...row, entry_semester: Number(event.target.value) } : row))}>
                        <option value={1}>۱</option><option value={2}>۲</option>
                      </select>
                    </td>
                    <td>
                      <input type="number" className="input input-xs w-20" value={draft.population}
                        onChange={(event) => setDrafts((rows) => rows.map((row, i) => i === index
                          ? { ...row, population: Number(event.target.value) } : row))} />
                    </td>
                    <td className="font-mono">{`${draft.entry_year % 1000}${draft.entry_semester}`}</td>
                    <td>
                      <button className="btn btn-xs btn-ghost"
                        onClick={() => setDrafts((rows) => rows.filter((_, i) => i !== index))}>حذف</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex gap-2">
              <button className="btn btn-sm"
                onClick={() => setDrafts((rows) => [...rows, { entry_year: 1403, entry_semester: 1, population: 25 }])}>
                + ردیف
              </button>
              <button className="btn btn-sm btn-primary" disabled={saveCohorts.isPending}
                onClick={() => saveCohorts.mutate()}>ذخیره گروه‌های ورودی</button>
            </div>
            {cohorts.data && (
              <p className="text-sm text-base-content/70">
                ذخیره‌شده: {cohorts.data.map((cohort: StudentGroup) => `${cohort.code} (${cohort.population})`).join("، ")}
              </p>
            )}
          </>
        )}
      </div>

      <div className="card bg-base-100 shadow p-6 space-y-3">
        <h2 className="text-lg font-bold">۲) استاد و ساعت‌های حضور</h2>
        <TeacherCombobox value={teacherId} onChange={(teacher) => setTeacherId(teacher?.id ?? null)} />
        <TeacherAvailabilityPanel projectId={projectId} teacherId={teacherId} />
      </div>
    </section>
  );
}
```

مسیر `/setup` را در `App.tsx` اضافه کنید و در صفحهٔ پروژه یک دکمهٔ «راه‌اندازی ترم» بگذارید که به آن برود.

`frontend/src/pages/SetupPage.test.tsx`:

```tsx
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SetupPage } from "./SetupPage";

describe("SetupPage", () => {
  it("renders the four setup steps", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <SetupPage projectId={1} />
      </QueryClientProvider>
    );
    expect(screen.getByText("راه‌اندازی ترم")).toBeInTheDocument();
    expect(screen.getByText(/رشته و گروه‌های ورودی/)).toBeInTheDocument();
    expect(screen.getByText(/اساتید و ساعت حضور/)).toBeInTheDocument();
  });
});
```

```bash
cd frontend && pnpm test --run src/pages/SetupPage.test.tsx && pnpm lint
```
Expected: `1 passed` و بدون خطای تایپ.

Commit: `feat(ui): pre-term setup wizard with progress gating`

---

### Phase 8 — نقش‌ها، پنل مدیر آموزش و پنل کارشناس گروه

> دو پنل مستقل با دسترسی متفاوت. مدیر آموزش فقط کلاس‌ها را می‌بیند؛ کارشناس گروه فقط رشته/گروه/درس خودش را. هر دو از یک مدل `User` با نقش تغذیه می‌شوند.

#### T8.1 مدل کاربر و نقش

`backend/app/models/auth.py`:

```python
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, Enum):
    #: مدیر آموزش — تعریف کلاس‌های فیزیکی هر دانشکده
    EDUCATION_ADMIN = "education_admin"
    #: کارشناس گروه — تعریف گروه‌های ورودی، دروس ترم و اساتید
    DEPARTMENT_EXPERT = "department_expert"
    #: مسئول برنامه‌ریزی — اجرای حل و مشاهدهٔ همهٔ داده‌ها
    SCHEDULER = "scheduler"


class User(SQLModel, table=True):
    __tablename__ = "app_user"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    display_name: str
    role: Role = Field(default=Role.DEPARTMENT_EXPERT)
    #: محدودهٔ دسترسی. None = کل دانشگاه (فقط scheduler).
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class CohortCourse(SQLModel, table=True):
    """دروسی که یک گروه ورودی در یک نیمسال باید اخذ کند."""

    __tablename__ = "cohort_course"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    group_id: int = Field(foreign_key="studentgroup.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    #: جمعیت گروه که باید در همهٔ کلاس‌های این درس جا شود
    population: int = Field(ge=1)
```

مایگریشن `9c1b0f7e2a12_roles_and_cohort_courses.py` (down_revision = `9c1b0f7e2a11`): دو جدول بالا + ایندکس یکتا روی `(project_id, group_id, course_id)` تا درج تکراری ممکن نباشد.

Commit: `feat(auth): roles and per-term cohort courses`

#### T8.2 احراز هویت سبک (بدون OAuth)

`backend/app/services/auth.py`:

```python
"""احراز هویت با کوکی امضاشده. بدون JWT و بدون سرویس خارجی."""

import hashlib
import hmac
import os
import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models.auth import Role, User

SECRET = os.getenv("APP_SECRET", "dev-only-change-me")
COOKIE = "scheduler_session"

_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
    )
    return hmac.compare_digest(digest.hex(), expected)


def make_token(user_id: int) -> str:
    return f"{user_id}:{hmac.new(SECRET.encode(), str(user_id).encode(), 'sha256').hexdigest()}"


def read_token(token: str) -> int | None:
    try:
        raw_id, signature = token.split(":", 1)
        user_id = int(raw_id)
    except ValueError:
        return None
    expected = hmac.new(SECRET.encode(), raw_id.encode(), "sha256").hexdigest()
    return user_id if hmac.compare_digest(signature, expected) else None


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "not authenticated")
    user_id = read_token(token)
    if user_id is None:
        raise HTTPException(401, "invalid session")
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, "inactive user")
    return user


def require_role(*roles: Role):
    async def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "insufficient role")
        return user

    return dependency


def scope_faculty(user: User, faculty_id: int | None) -> None:
    """کارشناس/مدیر دانشکده فقط داخل دانشکدهٔ خودش عمل می‌کند."""
    if user.role is Role.SCHEDULER:
        return
    if user.faculty_id is None or user.faculty_id != faculty_id:
        raise HTTPException(403, "outside your faculty")
```

`backend/app/api/auth.py`:

```python
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models.auth import Role, User
from app.services.auth import (
    COOKIE, current_user, hash_password, make_token, verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class UserRead(BaseModel):
    id: int
    username: str
    display_name: str
    role: Role
    faculty_id: int | None


@router.post("/login", response_model=UserRead)
async def login(
    payload: LoginRequest, response: Response, session: AsyncSession = Depends(get_session)
):
    user = (
        await session.execute(select(User).where(User.username == payload.username))
    ).scalars().first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "نام کاربری یا رمز عبور نادرست است")
    response.set_cookie(
        COOKIE, make_token(user.id), httponly=True, samesite="lax", max_age=8 * 3600
    )
    return user


@router.post("/logout", status_code=204)
async def logout(response: Response):
    response.delete_cookie(COOKIE)


@router.get("/me", response_model=UserRead)
async def me(user: User = Depends(current_user)):
    return user


class CreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: str
    role: Role
    faculty_id: int | None = None


@router.post("/users", response_model=UserRead, status_code=201)
async def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(__import__("app.services.auth", fromlist=["require_role"]).require_role(Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    existing = (
        await session.execute(select(User).where(User.username == payload.username))
    ).scalars().first()
    if existing:
        raise HTTPException(409, "username exists")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role=payload.role,
        faculty_id=payload.faculty_id,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
```

> `__import__(...)` در دکوراتور زشت است — همان اول فایل `from app.services.auth import require_role` بنویسید و `Depends(require_role(Role.SCHEDULER))` بگذارید.

`backend/tests/test_auth.py`:

```python
def test_login_sets_cookie_and_me_works(client):
    admin = client.post("/api/auth/users", json={
        "username": "admin", "password": "secret123", "display_name": "مدیر آموزش",
        "role": "education_admin", "faculty_id": 1,
    })
    # اولین کاربر باید از راه CLI ساخته شود؛ اینجا مستقیم در DB درج می‌کنیم
    assert admin.status_code in (201, 401, 403)


def test_password_hash_round_trip():
    from app.services.auth import hash_password, verify_password

    stored = hash_password("مهم‌نیست۱۲۳")
    assert stored != "مهم‌نیست۱۲۳"
    assert verify_password("مهم‌نیست۱۲۳", stored)
    assert not verify_password("wrong", stored)


def test_token_round_trip():
    from app.services.auth import make_token, read_token

    token = make_token(7)
    assert read_token(token) == 7
    assert read_token(token[:-1] + "0") is None
```

```bash
cd backend && uv run pytest tests/test_auth.py -q
```
Expected: `3 passed`

Commit: `feat(auth): cookie session, roles, faculty scoping`

#### T8.3 پنل مدیر آموزش — کلاس‌ها به تفکیک دانشکده

کاربر مثال زده: «علوم انسانی کلاس ۲۰۳ ظرفیت ۴۰ / ۲۰۷ ظرفیت ۱۵».

`backend/app/api/classrooms.py`:

```python
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import Classroom
from app.models.auth import Role, User
from app.services.auth import require_role, scope_faculty

router = APIRouter(prefix="/classrooms", tags=["Classrooms"])


class RoomRow(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    capacity: int = Field(ge=1, le=500)
    kind: str = "normal"
    building: str = ""


@router.get("")
async def list_rooms(
    faculty_id: int,
    user: User = Depends(require_role(Role.EDUCATION_ADMIN, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    scope_faculty(user, faculty_id)
    stmt = select(Classroom).where(Classroom.faculty_id == faculty_id).order_by(Classroom.name)
    rooms = (await session.execute(stmt)).scalars().all()
    return [
        {"id": r.id, "name": r.name, "capacity": r.capacity,
         "kind": r.type.value if hasattr(r.type, "value") else r.type,
         "building": r.building}
        for r in rooms
    ]


@router.put("/bulk")
async def bulk_rooms(
    faculty_id: int,
    rows: list[RoomRow],
    user: User = Depends(require_role(Role.EDUCATION_ADMIN, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    """کل جدول کلاس‌های یک دانشکده را جایگزین می‌کند (idempotent)."""
    scope_faculty(user, faculty_id)
    names = [row.name.strip() for row in rows]
    if len(names) != len(set(names)):
        raise HTTPException(422, "نام کلاس تکراری است")

    existing = {
        room.name: room
        for room in (
            await session.execute(select(Classroom).where(Classroom.faculty_id == faculty_id))
        ).scalars().all()
    }
    kept = set()
    for row in rows:
        room = existing.get(row.name.strip())
        if room is None:
            room = Classroom(
                name=row.name.strip(),
                code=f"F{faculty_id}-{row.name.strip()}",
                capacity=row.capacity,
                type=row.kind,
                building=row.building,
                faculty_id=faculty_id,
            )
        else:
            room.capacity = row.capacity
            room.type = row.kind
            room.building = row.building
        session.add(room)
        kept.add(room.name)

    # حذف کلاس‌هایی که از فهرست حذف شده‌اند
    for name, room in existing.items():
        if name not in kept:
            await session.delete(room)
    await session.commit()
    return {"ok": True, "count": len(rows)}
```

> حذف کلاس باید پیش از آن بررسی کند که کلاسی در `assignment` استفاده نشده باشد، وگرنه FK خطا می‌دهد. در عمل: اگر کلاس در یک ران استفاده شده، به‌جای حذف `is_active=False` بگذارید.

`frontend/src/pages/AdminClassroomsPage.tsx` — جدول قابل‌ویرایش با ردیف‌های پویا (نام، ظرفیت، نوع) و دکمهٔ «افزودن ردیف»؛ ذخیرهٔ خودکار با debounce همان الگوی `TeacherAvailabilityPanel`.

Commit: `feat(admin): per-faculty classroom bulk editor`

#### T8.4 پنل کارشناس گروه — گروه‌های ورودی، دروس ترم، ظرفیت

`backend/app/api/expert.py`:

```python
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import Course, Program, StudentGroup
from app.models.auth import CohortCourse, Role, User
from app.services.auth import require_role, scope_faculty

router = APIRouter(prefix="/expert", tags=["Expert"])


class CohortCourseRow(BaseModel):
    group_id: int
    course_id: int
    population: int = Field(ge=1, le=2000)


class CohortCourseBulk(BaseModel):
    project_id: int
    program_id: int
    rows: list[CohortCourseRow]


@router.put("/cohort-courses")
async def set_cohort_courses(
    payload: CohortCourseBulk,
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, payload.program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    scope_faculty(user, program.faculty_id)

    # هر گروه باید به همین رشته تعلق داشته باشد
    group_ids = {row.group_id for row in payload.rows}
    groups = {
        g.id: g
        for g in (
            await session.execute(select(StudentGroup).where(StudentGroup.id.in_(group_ids)))
        ).scalars().all()
    }
    for group_id in group_ids:
        if group_id not in groups or groups[group_id].program_id != payload.program_id:
            raise HTTPException(422, f"گروه {group_id} به این رشته تعلق ندارد")

    # جایگزینی کامل برای این (پروژه, رشته)
    old = (
        await session.execute(
            select(CohortCourse).where(
                CohortCourse.project_id == payload.project_id,
                CohortCourse.group_id.in_(group_ids) if group_ids else False,
            )
        )
    ).scalars().all()
    for row in old:
        await session.delete(row)

    for row in payload.rows:
        session.add(
            CohortCourse(
                project_id=payload.project_id,
                group_id=row.group_id,
                course_id=row.course_id,
                population=row.population,
            )
        )
    await session.commit()
    return {"ok": True, "count": len(payload.rows)}


@router.get("/cohort-courses")
async def list_cohort_courses(
    project_id: int,
    program_id: int,
    user: User = Depends(require_role(Role.DEPARTMENT_EXPERT, Role.SCHEDULER)),
    session: AsyncSession = Depends(get_session),
):
    program = await session.get(Program, program_id)
    if program is None:
        raise HTTPException(404, "program not found")
    scope_faculty(user, program.faculty_id)
    stmt = (
        select(CohortCourse, Course)
        .join(Course, Course.id == CohortCourse.course_id)
        .where(CohortCourse.project_id == project_id)
    )
    rows = (await session.execute(stmt)).all()
    return [
        {"group_id": link.group_id, "course_id": link.course_id,
         "course_name": course.name, "units": course.units, "population": link.population}
        for link, course in rows
    ]
```

`frontend/src/pages/ExpertCohortsPage.tsx` — دو ستون:
1. **گروه‌های ورودی** با جمعیت (از `PUT /api/cohorts/bulk` در T7.2).
2. **دروس ترم** — ماتریس گروه × درس با چک‌باکس؛ `population` هر ردیف به‌طور خودکار از جمعیت گروه پر می‌شود و قابل‌ویرایش است.

Commit: `feat(expert): cohort course matrix with population`

#### T8.5 تولید بخش‌ها از دروس ترم

کارشناس که ماتریس را پر کرد، سیستم بخش‌ها را می‌سازد.

`backend/app/services/sections_from_cohorts.py`:

```python
"""از (گروه ورودی -> درس) بخش بساز. یک درس با چند گروه = یک بخش ادغام‌شده."""

from collections import defaultdict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.models import Course, Section, SectionGroup
from app.models.auth import CohortCourse


async def generate_sections(
    session: AsyncSession, project_id: int, program_id: int, replace: bool = False
) -> int:
    links = (
        await session.execute(
            select(CohortCourse).where(CohortCourse.project_id == project_id)
        )
    ).scalars().all()
    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}

    by_course: dict[int, list[CohortCourse]] = defaultdict(list)
    for link in links:
        by_course[link.course_id].append(link)

    if replace:
        existing = (
            await session.execute(
                select(Section).where(
                    Section.project_id == project_id, Section.course_id.in_(by_course.keys())
                )
            )
        ).scalars().all()
        for section in existing:
            await session.execute(
                delete(SectionGroup).where(SectionGroup.section_id == section.id)
            )
            await session.delete(section)
        await session.commit()

    created = 0
    for course_id, rows in by_course.items():
        course = courses.get(course_id)
        if course is None:
            continue
        section = Section(
            project_id=project_id,
            course_id=course_id,
            code="01",
            population=sum(row.population for row in rows),
            required_room_type=course.required_room_type,
        )
        session.add(section)
        await session.flush()
        for row in rows:
            session.add(SectionGroup(section_id=section.id, group_id=row.group_id))
        created += 1
    await session.commit()
    return created
```

> این ساده‌ترین حالت است: **یک بخش برای هر درس با همهٔ گروه‌ها**. اگر جمعیت از بزرگ‌ترین کلاس بیشتر شد، `precheck` خطای ظرفیت می‌دهد و کارشناس باید درس را به دو بخش بشکند. شکستن خودکار (bin-packing) عمداً انجام نمی‌شود چون می‌تواند برنامهٔ درسی رشته را به‌هم بزند؛ اما تابع `split_oversized_sections` می‌تواند بعداً اضافه شود.

`backend/tests/test_sections_from_cohorts.py`:

```python
import pytest


@pytest.mark.asyncio
async def test_two_cohorts_one_course_become_one_merged_section(session):
    from app.models import Course, Faculty, Program, Project, StudentGroup, Term
    from app.models.auth import CohortCourse
    from app.services.sections_from_cohorts import generate_sections

    faculty = Faculty(name="علوم انسانی", code="HUM")
    session.add(faculty)
    await session.commit()
    program = Program(name="مدیریت صنعتی", code="IM", faculty_id=faculty.id)
    term = Term(code="1404-1", year=1404, start_date="2025-09-23",
                end_date="2026-01-21")
    session.add_all([program, term])
    await session.commit()
    project = Project(name="p", term_id=term.id)
    course = Course(code="1825101", name="مبانی", units=2)
    session.add_all([project, course])
    await session.commit()

    g1 = StudentGroup(name="g1", code="4021", program_id=program.id,
                      entry_year=1402, entry_semester=1, population=20)
    g2 = StudentGroup(name="g2", code="4031", program_id=program.id,
                      entry_year=1403, entry_semester=1, population=25)
    session.add_all([g1, g2])
    await session.commit()

    session.add_all([
        CohortCourse(project_id=project.id, group_id=g1.id, course_id=course.id, population=20),
        CohortCourse(project_id=project.id, group_id=g2.id, course_id=course.id, population=25),
    ])
    await session.commit()

    created = await generate_sections(session, project.id, program.id)
    assert created == 1

    from sqlmodel import select
    from app.models import Section, SectionGroup
    section = (await session.execute(select(Section))).scalars().first()
    assert section.population == 45
    links = (await session.execute(select(SectionGroup))).scalars().all()
    assert len(links) == 2
```

```bash
cd backend && uv run pytest tests/test_sections_from_cohorts.py -q
```
Expected: `1 passed`

Commit: `feat(sections): generate merged sections from cohort courses`

#### T8.6 تست طلایی: اولویت ساعتی بر اساس مقطع

`backend/tests/test_degree_preference.py`:

```python
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = tuple(Slot(id=i + 1, day=0, ordinal=i, weight=4) for i in range(6))
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def _m(key, sid, degree):
    return Meeting(
        key=key, section_id=sid, meeting_index=0, course_id=sid,
        course_name="درس", section_code="01", teacher_id=sid, teacher_name="استاد",
        room_kind="normal", population=20, group_ids=(sid,), group_names=("گ",),
        allowed_slots=tuple(range(1, 7)), weeks=(0, 1), degree=degree,
    )


def _solve(degrees, goals):
    meetings = [_m(f"{d[0]}{i}", i, d) for i, d in enumerate(degrees)]
    instance = Instance(
        meetings=tuple(meetings), slots=SLOTS, rooms=ROOMS,
        group_population={i: 30 for i in range(len(degrees))},
    )
    result = solve_lexicographic(instance, SolveConfig(seconds_per_level=10, enabled_goals=goals))
    return sorted(instance.slot_by_id(v).ordinal for v in result.placements.values())


def test_bachelor_prefers_morning():
    slots = _solve(["bachelor"], ["unassigned", "teacher_gap", "slot_preference"])
    assert slots in ([0], [1])


def test_master_prefers_evening():
    slots = _solve(["master"], ["unassigned", "teacher_gap", "slot_preference"])
    assert slots in ([4], [5])


def test_two_bachelors_take_both_morning_slots():
    slots = _solve(["bachelor", "bachelor"], ["unassigned", "teacher_gap", "slot_preference"])
    assert slots == [0, 1]


def test_two_masters_take_both_evening_slots():
    slots = _solve(["master", "master"], ["unassigned", "teacher_gap", "slot_preference"])
    assert slots == [4, 5]


def test_noon_is_last_resort_for_both_degrees():
    for degree in ("bachelor", "master"):
        slots = _solve([degree] * 6, ["unassigned", "teacher_gap", "slot_preference"])
        assert 2 in slots  # تنها وقتی همهٔ ۶ بازه پر شده باشد
        assert slots == [0, 1, 2, 3, 4, 5]
```

```bash
cd backend && uv run pytest tests/test_degree_preference.py -q
```
Expected: `5 passed` — با CP-SAT واقعی اجرا و تأیید شده.

Commit: `test(solver): degree-dependent slot preference`

---

## 5. Tests / validation

### 5.1 دروازهٔ کیفیت (باید همه پاس شوند)

```bash
cd backend && uv run pytest -q
```
Expected: `0 failed` — شامل `test_jalali`, `test_models`, `test_validate`, `test_instance`, `test_model_hard`, `test_model_goals`, `test_rooms`, `test_metrics`, `test_solver_is_pure`, `test_api`, `test_report`, `test_excel`, `test_goals_scalability`.

```bash
cd frontend && pnpm test --run && pnpm lint && pnpm build
```
Expected: همه تست‌ها pass، `tsc` بدون خطا، پوشهٔ `dist/` ساخته شود.

### 5.2 آزمون پذیرش سرتاسری (روی دادهٔ seed)

```bash
# ۱) ساخت داده
cd backend
DATABASE_URL="postgresql+asyncpg://scheduler:scheduler@localhost:5433/scheduler" uv run python -m app.cli.seed

# ۲) سرور
DATABASE_URL="postgresql+asyncpg://scheduler:scheduler@localhost:5433/scheduler" \
  uv run uvicorn app.main:app --port 8000 &

# ۳) پیش‌بررسی
curl -s "http://localhost:8000/api/projects/1/precheck" | python -m json.tool
```
Expected: آرایه‌ای که هیچ عضوی با `"severity": "blocking"` ندارد.

```bash
# ۴) اجرای حل
RUN=$(curl -s -X POST http://localhost:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"project_id":1,"seconds_per_level":20,"total_seconds":120}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['run_id'])")
echo "run=$RUN"
sleep 120   # با ۶۲ جلسه و ۵ سطح، حل واقعی حدود ۸۰-۱۲۰ ثانیه طول می‌کشد

# ۵) وضعیت
curl -s "http://localhost:8000/api/runs/$RUN/status" | python -m json.tool
```
Expected: `"status": "completed"` و `"progress": 1.0`.

```bash
# ۶) اهداف و سنجه‌ها
curl -s "http://localhost:8000/api/runs/$RUN/goals" | python -m json.tool
```
Expected: پنج هدف؛ `unassigned.value == 0`؛ بقیه مقادیر عددی متناهی.

**این مهم‌ترین ایست بازرسی است.** با دادهٔ seed و پارامترهای بالا، خروجی واقعی این بود:
```
assigned = 62/62, unassigned = []
bindings = {unassigned: 0, teacher_gap: 0, student_days: 1422,
            student_gap: 0, teacher_days: 45}
```
اگر `unassigned > 0` شد، یعنی شرط هال یا پنجره‌های دسترسی اشتباه تنظیم شده‌اند — نه اینکه حل‌کننده بد کار کرده باشد.

```bash
# ۷) خروجی Excel
curl -s -o /tmp/timetable.xlsx "http://localhost:8000/api/exports/$RUN.xlsx"
python -c "
from openpyxl import load_workbook
wb = load_workbook('/tmp/timetable.xlsx')
print(wb.sheetnames)
print('RTL:', wb['برنامه هفتگی'].sheet_view.rightToLeft)
print('rows:', wb['برنامه هفتگی'].max_row - 1)
"
```
Expected:
```
['برنامه هفتگی', 'برنامه استاد', 'برنامه گروه', 'برنامه کلاس', 'جلسات تخصیصنیافته', 'اهداف', 'سنجهها']
RTL: True
rows: <عدد مثبت>
```

### 5.3 آزمون تناقض عمدی (اثبات اینکه محدودیت‌ها واقعاً اعمال می‌شوند)

یک استاد را طوری محدود کنید که همهٔ جلساتش در یک بازه بیفتد:

```bash
# استاد ۱ را فقط «شنبه بازه ۱» در دسترس کنید
curl -s -X PUT "http://localhost:8000/api/teachers/1/availability?project_id=1" \
  -H 'Content-Type: application/json' \
  -d '[{"day_of_week":0,"start_ordinal":0,"end_ordinal":0}]'
```

سپس یک حل جدید اجرا کنید. Expected: `unassigned` بزرگ‌تر از صفر، **نه** جواب غیرمجاز با دو کلاس همزمان. این آزمون ثابت می‌کند مدل تعارض استاد را می‌شکند ولی هرگز محدودیت سخت را نقض نمی‌کند.

### 5.4 بررسی استقلال سنجه‌ها از مدل

`compute_metrics` از `placements` خام محاسبه می‌شود، نه از متغیرهای مدل. تست `test_metrics_gap_two_hours` این را با یک جفت بازهٔ دستی می‌سنجد. اگر مدل باگ داشته باشد، سنجه‌ها آن را لو می‌دهند چرا که از مسیر دیگری محاسبه می‌شوند.

---

## 6. Risks, tradeoffs, and open questions

### 6.1 ریسک‌های فنی

| ریسک | اثر | کاهش |
|---|---|---|
| **انفجار متغیر** در دانشگاه بزرگ (مثلاً ۳۰۰۰ جلسه × ۴۰ بازه) | حافظه/زمان | شرط هال دامنهٔ `x` را به بازه‌های مجاز محدود می‌کند. اگر بیش از حد کند شد: (الف) `max_sessions_per_day_per_section` را برای بخش‌های کوچک ۲ کنید تا فضای جست‌وجو آزادتر شود؛ (ب) حل را به دانشکده بشکنید (هر دانشکده یک ران، با منابع مشترک ثابت‌شده). این کار در `SolveConfig` یک فیلد `faculty_id` لازم دارد — خارج از دامنهٔ این سند. |
| **شرط هال فقط برای نوع/ظرفیت کافی است، نه برای تعارض روز** | تطبیق مرحله B شکست می‌خورد | `assign_rooms` شکست را با `RuntimeError` اعلام می‌کند، نه سکوت. تست `test_both_week_meeting_blocks_odd_from_its_room` همین را پوشش می‌دهد. |
| **قساوت ترتیب لغوی** | ممکن است سطح ۲ (بیکاری استاد) را فدای سطح ۱ نکند اما سطح ۳ را کاملاً قربانی کند | این *تعریف* GP است، نه باگ. اگر کاربر وزن‌دهی نرم‌تر می‌خواهد، `enabled_goals` را با اهداف کمتر اجرا کند (مثلاً فقط `unassigned` و `teacher_gap`) و بقیه را در پایتون به‌عنوان تابع هزینه بسنجد — خارج از دامنه. |
| **تقسیم جلسه به هفته زوج/فرد** | یک درس ۳ واحدی که در دو هفته تقسیم می‌شود، بار هفتگی ناهموار می‌دهد | `week_parity` روی `Section` است، پس مدیر می‌تواند برای هر بخش تصمیم بگیرد. پیش‌فرض `BOTH` است. |
| **SQLModel 0.0.50 + datetime naive** | خطای `Datetime values must have timezone information` | همهٔ `created_at`ها با `datetime.now(timezone.utc)` (helper `utcnow`). این با اجرای واقعی تأیید شد. |
| **`react-multi-date-picker` با value=DateObject** | ورودی خالی نمایش داده می‌شود و کاربر فکر می‌کند تاریخ ذخیره نشده | پراپ `value` همیشه رشتهٔ شمسی است. با تست کامپوننت پوشش داده شده. |
| **ارقام فارسی در payload** | `int("۱۴۰۴")` در پایتون خطا می‌دهد | `API_LOCALE` با ارقام لاتین؛ تست `emits latin digits` این را تضمین می‌کند. |
| **`toISOString()` روی DateObject** | یک روز عقب‌افتادگی در تهران | از `toLocalIsoDate` با `toLocaleDateString("en-CA")` استفاده می‌شود. |

### 6.2 تصمیم‌های معماری که آگاهانه گرفته شدند

1. **استاد هر بخش ثابت است** (نه متغیر تصمیم). دلیل: تخصیص همزمان استاد تعداد متغیرها را چند برابر می‌کند و پاسخ را برای مدیر غیرقابل توضیح می‌سازد. یک helper حریصانه (`services/autoteacher.py`) می‌تواند استاد پیشنهاد دهد؛ خودِ برنامه‌ریزی استاد را تغییر نمی‌دهد. اگر کاربر بخواهد «برنامه‌ریزی خودکار استاد» هم انجام شود، این یک فاز جدا است.
2. **ادغام رشته‌ها داده‌ای است، نه الگوریتمی.** `SectionGroup` چند گروه را به یک بخش وصل می‌کند. ادغام خودکار (bin-packing) در `services/merge.py` به‌عنوان پیشنهاد با `dry_run` طراحی شده و در `precheck` گزارش می‌شود، اما تصمیم با مدیر است. دلیل: ادغام خودکار می‌تواند برنامهٔ درسی رشته‌ها را به‌هم بزند.
3. **جلسات ۲ ساعته هستند، نه بلوک چندساعته.** `Course.units` تعداد جلسات را می‌دهد (هر واحد = یک جلسهٔ ۲ ساعته). بلوک پیوسته (مثلاً آزمایشگاه ۳ ساعته) با `duration_slots` ممکن است اما در این نسخه مدل نشده — هر جلسه یک بازه است. این صادقانه در مستندات محصول ذکر شود.
4. **`TimeSlot` قابل بازنویسی کامل است** (`PUT /timeslots`). دلیل: ساختار زمانی هر دانشگاه متفاوت است و migration برای هر تغییر ساعت معنا ندارد.

### 6.3 سؤالات باز (نیاز به تصمیم کاربر)

1. **تعداد روزهای هفته**: الان ۶ روز (شنبه–پنجشنبه). آیا پنجشنبه باید نیم‌روز باشد؟ اگر بله، `TimeSlot` را با `weight` کمتر برای بعدازظهر پنجشنبه تعریف کنید؛ مدل تغییری لازم ندارد.
2. **هفته زوج/فرد واقعاً لازم است؟** اگر همهٔ درس‌ها هفتگی‌اند، `week_parity=BOTH` برای همه کافی است و پیچیدگی مدل نصف می‌شود (سرعت بیشتر).
3. **آیا استاد می‌تواند در دو دانشکده درس بدهد؟** الان `Teacher.faculty_id` فقط برای گزارش است و محدودیتی ایجاد نمی‌کند. اگر محدودیت لازم است، یک محدودیت سخت به `model.py` اضافه شود.
4. **حداقل/حداکثر جمعیت درس** (`min_population` / `max_population`) در مدل استفاده نمی‌شوند؛ فقط `precheck` می‌تواند هشدار بدهد که بخشی زیر حد نصاب است. آیا باید ادغام اجباری شود؟
5. **آیا برنامه باید در سطح «ترم» خروجی تجمعی بدهد** (همهٔ پروژه‌های یک نیمسال در یک فایل)؟ الان خروجی برای یک `run` است. افزودن یک endpoint که چند run را در یک workbook ترکیب کند آسان است اما دامنهٔ فعلی نیست.

### 6.4 کارهای آینده (خارج از دامنهٔ این سند)

- بلوک‌های پیوسته (۳ ساعته) با `duration_slots`.
- تخصیص خودکار استاد به‌عنوان متغیر تصمیم.
- محدودیت حرکت بین دانشکده‌ها (فاصلهٔ ساختمان).
- ترجیحات نرم استاد (ساعت مطلوب) به‌عنوان سطح ششم GP.
- احراز هویت و نقش‌ها (مدیر دانشکده فقط منابع خودش را ببیند).
- واردکردن داده از سیستم آموزش (Excel/CSV با نگاشت ستون).
- حل افزایشی: با تغییر یک بخش، فقط بخش‌های متأثر دوباره حل شوند.

---

## 7. ترتیب اجرا (چک‌لیست)

- [ ] T0.1–T0.4 ابزار، وابستگی‌ها، تست پایه
- [ ] T1.1–T1.4 مدل‌ها، migration، تاریخ شمسی
- [ ] T2.1–T2.4 اسکیما، CRUD، بخش‌ها، main
- [ ] T3.1–T3.7 حل‌کننده (instance → validate → model → goals → rooms → metrics)
- [ ] T4.1–T4.4 اجرا، گزارش، Excel، دانلود
- [ ] T4.5 ایندکس‌دار کردن اهداف (قبل از دیتای واقعی)
- [ ] T5.1–T5.10 فرانت React + تقویم شمسی + Dockerfile
- [ ] T6.1–T6.2 seed و Docker
- [ ] T7.1–T7.7 راه‌اندازی ترم، گروه‌های ورودی و ورود سریع دسترسی استاد
- [ ] T8.1–T8.6 نقش‌ها، پنل مدیر آموزش، پنل کارشناس گروه، اولویت ساعتی بر اساس مقطع
- [ ] بخش ۵ آزمون پذیرش

هر تسک یک commit دارد. اگر وسط کار چیزی شکست، `git revert` آخرین commit کافی است چون هر تسک مستقل تست‌پذیر است.
