# طرح اجرای برنامه‌ریزی نیمسال دانشگاه

## هدف
از ساعت حضور اعلام‌شدهٔ استاد، درس‌های منتخب گروه و ظرفیت واقعی فضاها، برنامه‌ای بدون تعارض بسازیم که ابتدا بیشترین جلسات را پوشش دهد، سپس فاصلهٔ بین کلاس‌های استاد و هدررفت ظرفیت را کاهش دهد و تصمیم‌هایش برای مدیر ارشد قابل بررسی باشد.

## اکنون چه داریم؟

- Backend در `backend/app` است: FastAPI + SQLModel، SQLite برای تست و PostgreSQL در استقرار. UI در `frontend/src`، React/TypeScript و فارسی راست‌به‌چپ است. حل‌گر OR-Tools CP-SAT است؛ آن را بازنویسی نکنید.
- `Term` تقویم است و `Project` سناریوی یک ترم. در URLهایی مثل `/api/terms/{project_id}/rooms` شناسه **پروژه** است، نه `term_id`. همهٔ ورودی‌های سناریو را با همان کلید موجود نگه دارید. تغییر سناریوی الف نباید ب را عوض کند؛ فهرست فیزیکی کلاس‌ها و فهرست پایهٔ دروس مشترک‌اند.
- `backend/app/api/teachers.py` و `frontend/src/components/TeacherAvailabilityPanel.tsx` ثبت حضور ترمی دارند. `backend/app/services/instance_builder.py::_allowed_slots` در نبود پنجره همهٔ بازه‌ها را می‌دهد، هرچند `backend/app/solver/validate.py` خطای مسدودکننده دارد. این دو معنا باید یکی شوند.
- `backend/app/api/admin.py` و `frontend/src/pages/OfferingsPage.tsx` همین حالا انتخاب درس از چارت رشته را دارند؛ انتخاب با `TermCourse`، تقاضای ورودی با `CohortCourse` و جلسه با `Section` مدل شده است. این سه را یکی نکنید. تولید بخش‌ها در `backend/app/services/sections_from_cohorts.py` نوع پایه را روی بخش کپی می‌کند؛ این کار ارث‌بری آینده را می‌شکند.
- `Classroom` ظرفیت و نوع دارد؛ `ProjectRoomState` فعال/غیرفعال بودن در سناریو را دارد. `backend/app/api/catalog.py` نوشتن کلاس سراسری را فقط به scheduler می‌دهد؛ `backend/app/api/term.py` برای وضعیت کلاس از مجوز عمومی ورود اطلاعات استفاده می‌کند. تغییر صرفِ منو کافی نیست.
- `RoomType` در `backend/app/models/enums.py` پنج مقدار ثابت دارد؛ `CatalogPage.tsx` گزینه‌ها را از ثابت فرانت‌اند می‌سازد. در مقابل `backend/app/solver/instance.py` از ابتدا `kind: str` دارد. نیازی به تعریف مجدد متغیرهای زمان برای هر نوع کارگاه نیست.
- `backend/app/solver/goals.py` هدف واژگانی `teacher_gap` را به ازای استاد/روز/هفته روی گرید کامل روز حساب می‌کند؛ «قبل از اولین کلاس» و «بعد از آخرین کلاس» شکاف نیستند. `backend/app/solver/rooms.py` تخصیص کلاس بعد از تعیین زمان را انجام می‌دهد. `room_waste_seats` در `metrics.py` **گزارش** است، نه هدف حل زمان. `RunPanel.tsx` preset زمان دارد، نه مدیریت پایدار سیاست ترم. `SolverRun.config_json` جای موجود برای ثبت تنظیمات واقعی هر اجراست.
- `backend/app/services/progress.py` از کل فهرست استادان شروع می‌کند. فهرست گلستان را با استادان موظف همین پروژه یکی نگیرید. دادهٔ واقعی و CSV گلستان برای هیچ تستی لازم نیست.
- تغییرات ثبت‌نشده از قبل در README، گلستان و UI نقش‌ها وجود دارد؛ مبنا را working tree بگیرید. در گام‌های پایین فقط تغییرات خودتان را stage کنید. در این نوبت هیچ پیاده‌سازی یا تستی اجرا نشده است.

## معماری پیشنهادی

مدل موجود ترم، انتخاب درس، بازه، تولید بخش و حل دو مرحله‌ای را حفظ کنید؛ فقط یک واژه‌نامهٔ نوع فضا، یک override روی انتخاب درس ترم و یک سیاست ذخیره‌شده برای هر پروژه اضافه کنید. یک تابع مشترک نوع مؤثر را برای تولید گروه، پیش‌بررسی و حل برگرداند و مرجع دسترسی backend باشد. UI هر نقش، کار بعدی و دلیل آماده‌نبودن را نشان دهد؛ حل فقط از ورودی معتبر و یک نسخهٔ ثابت از سیاست اجرا شود.

## قرارداد محصول و تصمیم‌های اجرایی

| نقش موجود | کار اصلی | مرز دسترسی |
|---|---|---|
| `teacher` | انتخاب پروژه، اعلام یا اصلاح ساعت‌های خودش، دیدن برنامهٔ شخصی | شناسهٔ استاد از حساب لینک‌شده؛ دست‌کاری URL نباید استاد دیگری را قابل ویرایش کند |
| `department_expert` / `department_head` | انتخاب دروس، تعیین نیاز فضایی ترم، ثبت ورودی/جمعیت و استاد واجد صلاحیت | فقط رشته‌های منصوب در `UserProgram`؛ بدون تغییر کلاس سراسری، سیاست یا اجرای حل |
| `education_admin` | ثبت/اصلاح کلاس، ظرفیت، ساختمان، کاربری و تعطیلی همان ترم | انتخاب از انواع موجود؛ حق ساخت نوع یا اجرای حل ندارد؛ دسترسی‌های فعلی مدیریت استاد حفظ شود |
| `scheduler` | مدیر ارشد: همهٔ مراحل، حساب‌ها، واژه‌نامه، سیاست، اجرا و گزارش | بدون محدودیت رشته/استاد؛ داشتن همهٔ دسترسی‌ها به معنی مجازبودن ایجاد تداخل فیزیکی نیست |

۱. گردش پیشنهادی: «اعلام حضور ← انتخاب ارائه‌ها ← تأیید منابع ← پیش‌بررسی و حل ← مشاهدهٔ نتیجه». ورود اطلاعات مستقل را قفل ترتیبی نکنید: مدیر آموزش می‌تواند کلاس دائمی را زودتر ثبت کند؛ فقط اجرای حل نیازمند دادهٔ کافی است. ویرایش داده برای اجرای بعدی است، نه تغییر خودکار نتیجهٔ قبلی.
۲. نوع مؤثر = override بخش دستی، وگرنه override درس در پروژه، وگرنه نوع پایهٔ درس. `null` یعنی ارث‌بری؛ `normal` یعنی الزام صریح به آموزشی. هر کلاس فقط یک کاربری؛ کارگاه برق با جوشکاری یا کارگاه عمومی جایگزین نشود. تغییر پایهٔ درس سراسری است؛ تغییر ترمی نباید پایه یا ترم‌های دیگر را بنویسد.
۳. قید سخت: ساعت حضور، استاد مجاز، تعارض استاد/فضا/گروه دانشجو برای هفتهٔ مشترک، تعطیلی، نوع و ظرفیت، روز مجاز گروه و حد بار استاد. سیاست: سقف جلسات روزانهٔ یک بخش، سقف هفتگی استاد، اهداف نرم فعال و اولویت آن‌ها. `unassigned` همیشه اول؛ جدول ناقص با دلیل نمایش داده شود، نه با تخصیص نامعتبر. مدیر عدد/ترتیب را مدیریت می‌کند نه اینکه مثلاً کلاس ۲۵ نفره را برای ۳۰ نفر مجاز کند.
۴. تعریف بهره‌وری: برای زمان‌های انتخاب‌شده، مجموع `تعداد هفته‌های جلسه × (ظرفیت کلاس − جمعیت جلسه)` را کم کنید. نسبت اشغال = مجموع صندلیِ مصرفی / مجموع صندلیِ تخصیصی برای همان جلسات و هفته‌ها، نه میانگین درصدهای کلاس‌ها. درصد اشغالِ کلاس‌های تخصیص‌یافته با «درصد کل ساعات قابل استفادهٔ دانشگاه» فرق دارد. در این نسخه وعدهٔ بهینهٔ سراسریِ هم‌زمانِ زمان و فضا ندهید.

## روش اجرای گام‌ها (همهٔ فرمان‌ها برای نوبت اجرا، نه اکنون)

از ریشهٔ مخزن، یک بار در shell توسعه تعریف کنید:

```bash
B() { (cd backend && uv run --locked pytest -q "$@"); }
F() { (cd frontend && npm test -- "$@"); }
C() { git diff --cached --check && git diff --cached --stat && git commit -m "$1"; }
```

قبل از شروع: `git status --short; (cd backend && uv run --locked alembic heads); B; (cd frontend && npm test && npm run build)`؛ head مورد انتظار تا این بررسی `e71b3c5d90af`، تست‌های مبنا سبز و build موفق؛ اگر متفاوت است ابتدا اختلاف را ثبت کنید. برنامه زیر صف **ریزکار** است: در هر ردیف یک مثال/حالت، نه تمام یک صفحه در یک نشست. هر خانهٔ RED، GREEN و verify/commit یک قطعهٔ ۲–۵ دقیقه‌ای است؛ مهاجرت و آزمون واقعیِ دو DB از چند قطعه تشکیل می‌شوند. برای هر ردیف تست نام‌برده را اول بنویسید، فرمان همان ردیف را اجرا کنید (قرمز باید دقیقاً به علت رفتار گمشده باشد)، کمینهٔ تغییر را اعمال و همان فرمان را تکرار کنید (سبز). اگر رفتار از قبل درست بود، تست را به‌عنوان characterization نگه دارید و کد تولید اضافه نکنید. سپس `git add -p -- <فایل‌های همان ردیف>`، برای فایل **جدید خودتان** `git add -- <مسیر>`، و `C 'عنوان ردیف'`. هرگز `git add .` یا reset تغییرات قبلی نکنید.

### الف — جریان واقعی و مجوزها

**A1 | `strict teacher windows`** — در `backend/tests/test_term_workflow.py` تست زیر و در `backend/app/services/instance_builder.py::_allowed_slots` بلافاصله قبل از حلقه `if not windows: return []` اضافه شود. `B tests/test_term_workflow.py -k declared_windows`؛ قرمز: بازهٔ بدون اعلام پذیرفته می‌شود؛ سبز: فقط دو بازهٔ خواسته‌شده انتخاب می‌شوند. بازه‌های ordinal در این تست مصنوعی هستند؛ UI باید از ساعت واقعی TimeSlot استفاده کند.

```python
def test_declared_windows_only():
    from types import SimpleNamespace as N
    from app.services.instance_builder import _allowed_slots
    slots = [N(id=1, day_of_week=0, ordinal=3, start_time='14:00', end_time='16:00'),
             N(id=2, day_of_week=4, ordinal=1, start_time='10:00', end_time='12:00'),
             N(id=3, day_of_week=4, ordinal=2, start_time='12:00', end_time='14:00')]
    windows = [N(day_of_week=0, start_ordinal=3, end_ordinal=3),
               N(day_of_week=4, start_ordinal=1, end_ordinal=1)]
    assert _allowed_slots(slots, [], None) == []
    assert _allowed_slots(slots, windows, None) == [1, 2]
    assert _allowed_slots(slots, windows, {4}) == [2]
```

**A2 | `scope attendance to teacher and project`** — `backend/tests/test_teachers.py`, `backend/app/api/teachers.py`, `frontend/src/components/TeacherAvailabilityPanel.tsx`, `frontend/src/pages/MyAvailabilityPage.tsx`. ابتدا تست `test_own_windows_are_project_specific`: با حساب لینک‌شده شنبه و چهارشنبه را PUT و GET کنید؛ GET پروژه دوم خالی؛ PUT همین حساب برای استاد دوم 403؛ PUT مدیر برای هر دو 204. با `B tests/test_teachers.py -k own_windows` و `F src/components/AvailabilityGrid.test.tsx` بررسی کنید. فقط در صورت قرمز، guard موجود `can_edit_teacher` و فیلتر `(teacher_id,project_id)` را در مسیر ضعیف اعمال کنید. در grid روز شنبه=۰ و چهارشنبه=۴، شروع شامل و پایان ساعت غیرشامل؛ ۱۲–۱۴ را با انتخاب ۱۰–۱۲ علامت نزنید. تغییر پروژه فرم قبلی را پاک/بازخوانی کند.

**A3 | `education manages room inventory`** — در `backend/tests/test_term_workflow.py`:

```python
def test_education_creates_valid_room(education_client):
    body = {'code':'E-10','name':'آموزشی ۱۰','capacity':30,'type':'normal'}
    assert education_client.post('/api/classrooms', json=body).status_code == 201
    assert education_client.post('/api/classrooms', json={**body,'code':'BAD','capacity':0}).status_code == 422
```

`B tests/test_term_workflow.py -k education_creates_valid_room`؛ ابتدا 403، سپس 201/422. در `backend/app/api/catalog.py` فقط `room_router.write_roles=(Role.SCHEDULER, Role.EDUCATION_ADMIN)`؛ در `backend/app/schemas/catalog.py` برای `ClassroomWrite` از `from pydantic import Field` و `capacity: int = Field(ge=1)` استفاده کنید. برای کلاس استفاده‌شده حذف فیزیکی نکنید: UI بایگانی با `is_active=false`، API حذف مرجع‌دار 409؛ تست جدا `-k referenced_room` با assignment یا `ProjectRoomState`، شناسه و تاریخچه بعد از رد حذف ثابت بمانند؛ در صورت نیاز router اختصاصی کلاس، نه تغییر رفتار حذف همهٔ CRUDها.

**A4 | `term room authority`** — `backend/app/api/term.py::set_room_state` فقط `Depends(require_role(Role.SCHEDULER, Role.EDUCATION_ADMIN))`؛ guard عمومی سایر handlerها تغییر نکند. در `backend/tests/test_term_workflow.py` حالت‌های `test_term_room_authority` (کارشناس و مدیر گروه 403، آموزش و مدیر ارشد 204) و `test_room_can_be_disabled_only_for_one_term` را با `B tests/test_term_workflow.py -k 'term_room_authority or disabled_only'` بررسی کنید؛ `active_classrooms` باید کلاس globally inactive را حتی با override فعال برنگرداند.

### ب — کاربری‌های قابل تعریف و حفظ داده

**B1 | `room kind vocabulary`** — `backend/app/models/resources.py`، `backend/app/models/__init__.py`، فایل جدید `backend/app/services/room_kinds.py` و `backend/tests/test_room_kinds.py`. نام جدول `room_kind`، کلید پایدار، عنوان قابل تغییر، غیرفعال‌سازی به جای حذف. seed زیر را در تراکنش و به صورت insert-if-missing اجرا کنید؛ هر راه‌اندازی عنوان و تغییرات کاربر را بازنویسی نکند. تست `B tests/test_room_kinds.py -k seed` دو بار seed و یک تغییر عنوان میانه، انتظار ۹ کلید یکتا و حفظ عنوان.

```python
class RoomKind(SQLModel, table=True):
    __tablename__ = 'room_kind'
    code: str = Field(primary_key=True, max_length=64)
    label: str = Field(max_length=100)
    is_active: bool = True
```
```python
ROOM_KIND_SEEDS = {'normal':'آموزشی', 'computer_site':'سایت کامپیوتر', 'lab':'آزمایشگاه',
                   'workshop':'کارگاه عمومی', 'gallery':'گالری', 'gym':'سالن ورزشی',
                   'painting':'کارگاه نقاشی', 'welding':'کارگاه جوشکاری', 'electrical':'کارگاه برق'}
```

**B2 | `migrate legacy room codes`** — فایل جدید `backend/migrations/versions/f12a810bc901_room_kinds.py` بعد از `e71b3c5d90af` و `backend/app/services/migrations.py`. در `backend/tests/test_room_kind_migration.py` تست ارتقا از schema قدیمِ دارای `COMPUTER_SITE`، `normal` و section با NULL؛ انتظار کدهای lowercase، همان idها و NULL و امکان ثبت `gym`. ابتدا جدول مرجع/seed، سپس برای `classroom.type`, `course.required_room_type`, `section.required_room_type` ستون موقت VARCHAR(64)، backfill با `lower(cast(old as varchar))`، اعتبارسنجی شمارش/کلید ناشناس (توقف با نام جدول، نه map به normal)، جایگزینی ستون‌ها و FK. `section` nullable، دو مورد دیگر NOT NULL؛ روی PostgreSQL به enum بومی مقدار جدید ننویسید، SQLite از batch recreation با حفظ FKها و indexها استفاده کند. `backend/app/models/resources.py`, `backend/app/models/teaching.py`: نوع ستون‌های نهایی `str`/`Optional[str]` با `foreign_key='room_kind.code'`؛ نام JSON همان قبلی. مسیر بدون Alembic نباید بی‌صدا روی schema قدیم کار کند: `backend/app/main.py`/`ensure_schema` برای DB خالی seed idempotent و برای ستون‌های قدیمی بدون revision جدید خطای روشن «الزام اجرای migration» بدهد، نه DDL موازی متفاوت. downgrade هنگام وجود کد سفارشی fail-fast؛ قبل از rollout بکاپ. بررسی: `B tests/test_room_kind_migration.py` و روی **DB موقت** PostgreSQL با `TEST_POSTGRES_URL` همان تست را parametrized کنید؛ skip شدن PostgreSQL مجوز استقرار نیست.

**B3 | `manage room kinds`** — `backend/app/api/room_kinds.py` جدید، mount در `backend/app/main.py` در `_not_teacher`. قرارداد `GET /api/room-kinds` آرایهٔ `{code,label,is_active}` مرتب بر اساس code؛ POST همان ورودی، 201؛ PATCH `/{code}` فقط label/is_active، 200؛ PUT/DELETE و تغییر code ممنوع. هر دو write با scheduler-only، duplicate 409، code مطابق `^[a-z][a-z0-9_]{0,63}$`، عنوان trimmed و غیرخالی، `normal` قابل غیرفعال‌شدن نیست (409). `backend/tests/test_room_kinds.py`: `B tests/test_room_kinds.py -k management`؛ آموزش GET=200، POST=403؛ مدیر `ceramics` می‌سازد و به «کارگاه سفال» تغییر عنوان می‌دهد، POST تکراری 409. خطای یکتایی DB در race را rollback کنید.

**B4 | `validate every kind writer`** — `backend/app/api/catalog.py`, `backend/app/api/crud.py`, `backend/app/api/sections.py`, `backend/app/services/room_kinds.py`, `backend/app/services/import_offerings.py`, `backend/app/cli/seed.py`. تابع مشترک `require_assignable_kind(session, code, previous=None)`؛ NULL مجاز فقط برای override، کد ناشناخته یا غیرفعال در انتساب جدید 422؛ ویرایش عنوان اتاقی که کد قبلیِ بایگانی‌شده دارد مجاز. اگر hook روی CRUD افزودید آن را اختیاری و فقط برای course و classroom نصب کنید. enum فقط به‌عنوان ثابت seed قدیمی بماند، تبدیل `RoomType(custom_code)` ممنوع. `B tests/test_room_kinds.py -k writers`؛ تست جدولی روی classroom/course/section، کد فعال سفارشی round-trip، ناشناس رد، سابقه با کد بایگانی‌شده خوانا. checkpoint: `git grep -n 'RoomType(' -- backend/app`؛ هیچ call سایت داده‌محور نباشد.

### پ — انتخاب درس، ارث‌بری و آماده‌بودن

**P1 | `effective room kind`** — فایل `backend/app/services/room_kinds.py` و `backend/tests/test_room_kinds.py`؛ `B tests/test_room_kinds.py -k precedence`، قرارداد کامل:

```python
def effective_room_kind(section: str | None, term: str | None, course: str) -> str:
    return section or term or course
```
```python
def test_precedence():
    from app.services.room_kinds import effective_room_kind as kind
    assert kind(None, None, 'lab') == 'lab'
    assert kind(None, 'gym', 'lab') == 'gym'
    assert kind('normal', 'gym', 'lab') == 'normal'
```

**P2 | `term course kind override`** — `backend/app/models/auth.py::TermCourse`: `required_room_type: Optional[str] = Field(default=None, foreign_key='room_kind.code')`. مهاجرت `backend/migrations/versions/f12a810bc902_term_kind.py` بعد از `f12a810bc901`؛ نصب تازه از metadata و ارتقای موجود با Alembic. در `backend/app/api/admin.py` مقدار را به GET فعلی offerings اضافه کنید؛ مسیر جدید `PUT /api/admin/terms/{project_id}/offerings/{course_id}/room-kind`، بدنه `{"required_room_type":"gym"}` یا همان فیلد با مقدار null، پاسخ 204. همان مجوز و دامنهٔ انتخاب درس در سرور؛ پروژه یا انتخاب ناموجود 404، خارج از دامنه 403. **در PUT جمعی انتخاب‌ها** فقط اختلاف مجموعهٔ انتخابی و فعلی در scope حذف/اضافه شود؛ انتخاب مجدد نباید override را پاک کند. در `backend/tests/test_roles_panel.py`: `B tests/test_roles_panel.py -k offering_kind`؛ ترم A gym، B ارثی؛ ذخیرهٔ مجدد انتخاب‌ها، ویرایش رشته غیرمجاز، بازگشت به null و shared-course طبق همان semantics فعلیِ `(project_id,course_id)`.

**P3 | `consistent generation and solving`** — `backend/app/services/sections_from_cohorts.py` و `backend/app/services/instance_builder.py`؛ یک SELECT روی `TermCourse` در همان پروژه، dict بر اساس course_id، نه یک query برای هر جلسه. برای اندازهٔ سطل از نوع مؤثر استفاده کنید؛ بخش تولیدشده `required_room_type=None`، بخش دستی override خود را حفظ کند. در `backend/tests/test_sections_from_cohorts.py` تست `test_term_kind_guides_generation_and_instance`: کلاس عادی ۸۰، سایت ۳۰، دو ورودی ۲۰ نفر، درس پایه عادی ولی override سایت ⇒ دو بخش، هر دو Meeting.kind از `room_kind` برابر `computer_site`. تغییر پروژه دیگر بی‌اثر. `B tests/test_sections_from_cohorts.py -k term_kind`؛ بخش‌های قدیمی با override غیرخالی را خودکار پاک نکنید (تشخیص دستی/کپی قابل اطمینان نیست).

**P4 | `project readiness uses participants`** — `backend/app/services/progress.py`, `backend/app/api/projects.py`, `backend/app/api/runs.py`, `backend/tests/test_term_workflow.py`. denominator: اعضای فعال `ProjectTeacher` پروژه و استادان واقعاً انتخاب‌شده در `CohortCourse`/`Section` همین پروژه؛ خارج از این مجموعه فقط در فهرست سراسری نمایش داده شوند. صلاحیت/حضور استاد دارای جلسه و معتبر بودن منابع شرط اجرای حل؛ استاد دعوت‌شدهٔ بدون جلسه در درصد پاسخ‌گویی بیاید ولی مانع حل نباشد. آماده‌سازی گروه بر اساس CohortCourse به تنهایی به معنی وجود Section قابل حل نیست. حفظ فیلتر رشته/گروه در پاسخ progress. برای `test_roster_readiness` استاد بی‌ربط در پروژه B اضافه کنید؛ percent/ready پروژه A نباید تغییر کند. تست قبلی که کل directory را denominator فرض می‌کند، صریحاً عضو پروژه بسازد. `B tests/test_term_workflow.py -k 'progress or roster_readiness'`.

**P5 | `hard checks cannot be forced`** — `backend/app/api/runs.py` و `backend/app/solver/validate.py`؛ endpoint قبل از queue هم آمادگی و هم blocking های `validate(build_instance(...))` را بررسی کند؛ در worker نیز بلافاصله قبل حل دوباره با دادهٔ واقعی بررسی شود. `force` هرگز تداخل، عدم حضور، استاد نامعتبر، نوع ناموجود یا کمبود ظرفیت را دور نزند. منابع هم‌نوع با ظرفیت کافی ولی تعطیل در **تمام** slotهای مجاز: `no_available_room_slot`، پاسخ 409 پیش از ایجاد run. در `backend/tests/test_term_workflow.py` تست `forced_invalid_room`؛ `B tests/test_term_workflow.py -k 'forced_invalid_room or rejected_when_data'`؛ انتظار 409 با کد و section_id، نه 202 یا 500. کمبود مشترک منابع که فقط در حل معلوم می‌شود، با `UnassignedSession` گزارش شود، نه جعل ظرفیت.

### ت — سیاست و کیفیت تخصیص

**T1 | `validated project policy`** — فایل جدید `backend/app/schemas/policy.py`، تست `backend/tests/test_policy.py`؛ مبنای schema قابل کپی:

```python
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.solver.goals import DEFAULT_ORDER

class PlanningPolicy(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled_goals: list[str] = Field(default_factory=lambda: list(DEFAULT_ORDER))
    max_sessions_per_day_per_section: int = Field(default=1, ge=1, le=6)
    minimize_room_waste: bool = True

    @field_validator('enabled_goals')
    @classmethod
    def valid_order(cls, goals: list[str]) -> list[str]:
        if goals[:1] != ['unassigned'] or len(goals) != len(set(goals)) or set(goals) - set(DEFAULT_ORDER):
            raise ValueError('هدف پوشش باید اول باشد؛ اهداف باید معتبر و یکتا باشند.')
        return goals
```

`B tests/test_policy.py -k order`؛ تست `[]`, هدف ناشناخته، تکراری، unassigned در انتها و حد صفر مردود؛ `['unassigned','teacher_gap']` مجاز. هدف خاموش به معنای حذف فقط همان ترجیح است.

**T2 | `persist and snapshot policy`** — `backend/app/models/planning.py::Project` ستون `policy_json: str = Field(default='{}')`، revision جدید `backend/migrations/versions/f12a810bc903_project_policy.py` با server_default `'{}'` برای پروژه‌های قدیم. `backend/app/api/projects.py`: GET/PUT `/{project_id}/policy` فقط scheduler، 404 پروژه ناموجود، 422 سیاست نامعتبر؛ GET شامل `{policy,hard_constraints,available_goals}`، PUT فقط PlanningPolicy. در `backend/app/api/runs.py` تنظیمات زمانی موقت را از سیاست جدا کنید، policy را در `config_json` **هنگام enqueue** ثبت و همان را به worker بدهید؛ اگر caller قدیمی `enabled_goals` می‌فرستد همان validator، به‌عنوان override فقط برای همان run و در snapshot منعکس شود. با `dataclasses.replace(instance,max_sessions_per_day_per_section=...)` سقف را قبل از validate و solve یکسان اعمال کنید. UI نباید مقدار default سرور را با لیست ثابت خود overwrite کند. `B tests/test_policy.py -k 'permissions or snapshot or isolation'`؛ بعد از enqueue سیاست A را عوض کنید؛ config_json اجرای قبل ثابت، پروژه B default. برای تست صف از monkeypatch روی `_execute_run` استفاده کنید تا DB واقعی باز نشود.

**T3 | `tight fit for fixed placements`** — `backend/app/solver/rooms.py`: زمان انتخاب‌شده را دست نزنید. اگر سیاست فعال است، برای هر `(slot,kind)` جدا exact matching کم‌هزینه بسازید، متغیر صفر/یک فقط برای جفت سازگار؛ هر جلسه دقیقاً یک کلاس، هر `(room,week)` حداکثر یک جلسه، یک انتخاب برای BOTH در هر دو هفته. minimize `sum(len(m.weeks)*(r.capacity-m.population)*x[m,r])`. برای bucket تک‌جلسه‌ای کافی است کوچک‌ترین `(capacity,id)` مجاز را انتخاب کنید. از OR-Tools موجود استفاده کنید؛ solver محلی `num_search_workers=1`، ترتیب ورودی پایدار؛ برای کل مرحله یک بودجهٔ زمانی نه چند ثانیه ضرب در هر bucket. در timeout پاسخ feasible را نگه دارید، برای UNKNOWN از تطبیق معتبر فعلی استفاده کنید و وضعیت اثبات را ثبت کنید؛ اگر fallback هم شکست خورد خروجی ناقص را موفق نخوانید. در حالت policy=false تطبیق فعلی. `backend/tests/test_rooms.py`: با fixture `_m`, `SLOTS` دو اتاق ۳۰/۱۰۰، یک BOTH ده‌نفره، دو جلسهٔ تک‌هفته‌ای ۲۰نفری فرد/زوج؛ همه در یک slot. نمونهٔ متمایزکننده: سه اتاق ۲۰/۴۰/۱۰۰ و جلسه BOTH ده‌نفره + odd و even هر کدام ۴۰: اتاق ۱۰۰ نباید استفاده شود. `B tests/test_rooms.py`؛ oracle مستقل با `itertools.product` روی حداکثر ۳ اتاق/۴ جلسه، همهٔ جواب‌های بدون تداخل را enumerate و هزینهٔ خروجی را با minimum مقایسه کنید. به شناسهٔ دلخواه در تساوی وابسته نشوید. برای حالت سیاست روشن در `backend/app/api/runs.py` flag snapshot را به `assign_rooms` منتقل کنید.

**T4 | `measure room and teacher outcomes`** — `backend/app/solver/metrics.py`, `backend/app/services/report.py`, `backend/tests/test_metrics.py`. `room_waste_seats` قدیمی را برای مصرف‌کنندهٔ قدیمی نگه دارید؛ کلیدهای جدید `empty_seat_weeks`, `used_seat_weeks`, `allocated_seat_weeks`, `room_fill_pct`؛ اگر مخرج صفر است درصد `null`. نمونه:۲۰ نفر در اتاق ۳۰ و BOTH ⇒ ۴۰ مصرف،۶۰ تخصیص،۲۰ خالی،۶۶٫۶۷٪. ساعت شکاف بین دو کلاس روز، علیرغم ممنوع بودن بازهٔ وسط، در هفتهٔ متناظر شمارش شود؛ روز بدون کلاس صفر. `B tests/test_metrics.py tests/test_goal_value.py tests/test_lexicographic_integrity.py`؛ fixture مقایسهٔ دو چینش با پوشش یکسان و `teacher_gap` فعال، چینش بدون شکاف ارجح؛ با timeout فقط feasible بنویسید نه «بهینهٔ اثبات‌شده».

### ث — رابط‌های کاری و تحویل

| ریزکار / فایل‌ها | RED → GREEN و معیار پذیرش |
|---|---|
| U1 `room workspace by role` — `frontend/src/lib/roles.ts`, `frontend/src/App.tsx`, `frontend/src/App.test.tsx` | `F src/App.test.tsx -t 'room workspace'`؛ برای آموزش صفحهٔ اصلی «کلاس‌ها و ظرفیت» و مسیر `/rooms`، برای scheduler لینک همین صفحه؛ سایر نقش‌ها حتی با URL مستقیم وارد نشوند. دسترسی فعلی مدیر آموزش به اساتید را برندارید؛ انتظار قدیمی landing را آگاهانه به‌روز کنید. |
| U2 `inventory form` — `frontend/src/pages/RoomsPage.tsx` و `RoomsPage.test.tsx` جدید، `frontend/src/lib/api.ts` | `F src/pages/RoomsPage.test.tsx`؛ لیست با کد، نام، ساختمان، ظرفیت، نوع و وضعیت؛ ایجاد و ویرایش؛ `min=1`، خطای 422 کنار فیلد؛ گزینه‌های نوع از API. برای تعطیلی ترمی ProjectPicker اجباری و نام ترم کنار سوییچ؛ تغییر وضعیت جهانی با وضعیت ترم اشتباه نشود. تست موفق و شکست mutation، invalidation کلیدهای rooms و readiness همان پروژه. |
| U3 `dynamic kind selectors` — `frontend/src/pages/CatalogPage.tsx`, `frontend/src/lib/format.ts`, `frontend/src/components/RoomKindSelect.tsx` و `RoomKindSelect.test.tsx` جدید | `F src/components/RoomKindSelect.test.tsx`؛ `<select>` با label فارسی، value کد، گزینهٔ `value=""` در override یعنی null. گزینهٔ سفارشی از GET بدون rebuild می‌آید؛ کد بایگانی‌شدهٔ انتخابی برای سابقه قابل خواندن ولی غیرقابل انتخاب جدید. در `/rooms` فقط scheduler فرم code+label و بایگانی را ببیند، PATCH تغییر عنوان همهٔ selectorها را invalidate کند. |
| U4 `offering override` — `frontend/src/pages/OfferingsPage.tsx`, `frontend/src/pages/OfferingsPage.test.tsx`, `frontend/src/lib/api.ts` | `F src/pages/OfferingsPage.test.tsx`؛ کنار هر درس منتخب «پایه: آموزشی / این ترم: سالن ورزشی»، برگشت به ارث‌بری؛ برای درس جدید اول ذخیرهٔ انتخاب، سپس فعال شدن override. خطای 403/422 فارسی، بدون نمایش موفقیت کاذب. تست تعویض پروژه: انتخاب/override قبلی در پروژه بعدی نشت نکند. |
| U5 `readiness checklist` — `frontend/src/pages/ProgressPage.tsx`, `frontend/src/pages/ProjectPage.tsx`, `frontend/src/components/RunPanel.tsx`, `frontend/src/pages/ProgressPage.test.tsx` | `F src/pages/ProgressPage.test.tsx`؛ چهار ردیف حضور، ارائه/استاد، فضا، حل؛ هر مانع همراه ترم، تعداد، نمونه و لینک اقدام برای نقش مجاز. کاربر غیرمجاز فقط توضیح ببیند. ۱۰۰٪ حضور تنها مساوی آمادگی اجرا نیست. نتیجه ناقص تعداد جلسات بی‌تخصیص و علت را نشان دهد. |
| U6 `policy editor` — `frontend/src/components/PlanningPolicyPanel.tsx`, `PlanningPolicyPanel.test.tsx` در همان پوشه، `frontend/src/components/RunPanel.tsx`, `frontend/src/lib/api.ts` | `F src/components/PlanningPolicyPanel.test.tsx`؛ مدیر ارشد از صفحه پروژه فهرست همه قیود سخت و محل تنظیم منبع آن‌ها، سقف جلسات، اولویت بالا/پایین، فعال/غیرفعال کردن هدف و best-fit را می‌بیند؛ unassigned قابل حذف/جابه‌جایی نیست. موش و کیبورد، label فارسی؛ ذخیره، بازخوانی و نمایش خطای سرور. `LEVEL_ORDER` فقط fallback تاریخچه باشد؛ روند اجرای جدید ترتیب snapshot را نمایش دهد. |
| U7 `outcome report` — `frontend/src/pages/ReportPage.tsx`, `frontend/src/pages/ReportPage.test.tsx`, `frontend/src/lib/api.ts` | `F src/pages/ReportPage.test.tsx`؛ «جلسات تخصیص‌نیافته»، «ساعات خالی استاد بین کلاس‌ها»، «درصد اشغال کلاس‌های تخصیص‌یافته»، سیاست و وضعیت حل. صفر معتبر را با مقدار ناموجود یکی نکنید؛ اجرای قدیمی فاقد KPI با «ثبت نشده» نمایش یابد. |

## تست تحویل و توقف انتشار

1. فایل جدید `backend/tests/test_semester_acceptance.py`؛ از fixtureهای `backend/tests/conftest.py` و `_term_and_project` در `backend/tests/test_term_workflow.py` استفاده کنید. با دادهٔ مصنوعی دو پروژه، دو رشته و دو حساب استاد بسازید. مطابق ترتیب محصول با sessionهای مستقل وارد شوید: استاد دو پنجرهٔ نمونه را اعلام می‌کند؛ کارشناس درس ۲۰ نفرهٔ دوواحدی و استاد مجاز را انتخاب می‌کند؛ مدیر ارشد نوع فضا می‌سازد؛ آموزش کلاس هم‌نوع ۲۵ و کلاس نامتناسب ۸۰ را وارد می‌کند؛ مدیر سیاست ذخیره می‌کند. مسیر تولید بخش و `build_instance → solve_lexicographic → assign_rooms → compute_metrics` واقعی باشد، نه mock حل‌گر. تست ادغام صف/worker را جدا با session factory متصل به همان DB موقت اجرا کنید. انتظار: یک جلسه BOTH، صفر تعارض، صفر شکاف، دقیقاً یکی از دو پنجرهٔ اعلام‌شده، کلاس ۲۵، اشغال ۸۰٪؛ هیچ تغییر در پروژهٔ دوم. اگر همان کلاس تعطیل شد و جایگزین هم‌نوع نداریم، 409 و پیام علت؛ با رفع مانع دوباره برنامه معتبر. `B tests/test_semester_acceptance.py`.
2. ماتریس مجوز را روی API واقعی برای هر action مثبت/منفی بررسی کنید؛ مخفی‌بودن یک دکمه تست امنیت نیست. `B tests/test_roles_panel.py tests/test_auth.py tests/test_term_workflow.py tests/test_policy.py` و `F src/App.test.tsx`؛ همه سبز.
3. `B && (cd frontend && npm test && npm run build) && git diff --check`؛ exit 0. در `README.md` مسیر پنج نقش، مثال شنبه/چهارشنبه، تفاوت شرط سخت و ترجیح، نحوهٔ backup/migrate/restore و معنی KPI را ثبت کنید. برای پذیرش دیداری فقط حساب‌های fixture و دادهٔ مصنوعی، بدون فایل `.env` تولید یا CSV شخصی.
4. روی کپی بی‌نام دادهٔ نماینده یا fixture مصنوعی هم‌اندازهٔ دانشگاه، پیکربندی قدیم/جدید با seed، بودجه و سخت‌افزار یکسان؛ ثبت wall time، تعداد بی‌تخصیص، gap، empty seat-weeks، درصد و status. اگر تغییری در سیاست زمان نداده‌ایم، جای‌گذاری‌های یکسان را به دو matcher بدهید؛ روش جدیدِ اثبات‌شده نباید هزینهٔ بیشتر یا تخصیص کمتر بدهد. بدون تست upgrade در هر دو DB، بدون تطبیق هویت رکوردهای قدیم، یا با هر تداخل فیزیکی، انتشار ممنوع است.

## ریسک، مرز نسخه و تصمیم‌های باز

- هدف کاهش زمان بی‌کاری استاد با کوچک‌کردن کلاس فرق دارد. پیش‌فرض، پوشش همهٔ جلسات و سپس شکاف استاد را جلوتر می‌گذارد. اگر دانشگاه بخواهد زمان کلاس‌ها نیز برای صرفه‌جویی فضایی جابه‌جا شود، به مقایسهٔ مدل یکپارچهٔ زمان/اتاق با مدل فعلی و بودجهٔ مستقل نیاز است؛ در نسخه اول ادعای آن را نکنید.
- مدل فعلی انتخاب ترمی برای `(پروژه، درس)` مشترک است. اگر دو رشته برای یک درس مشترک کاربری متفاوت می‌خواهند، در این نسخه override دستیِ بخش توسط مدیر راه‌حل است؛ کلید term_course را بدون تصمیم آموزشی تغییر ندهید. درس ترکیبی نظری/عملی با دو نوع فضا در یک بخش، خارج از این نسخه است؛ دو بخش مستقل تعریف شود.
- تغییرات ترمی به پروژه محدودند. اگر چند سناریوی یک نیمسال باید **عیناً** یک اعلام حضور داشته باشند، به تصمیم انتقال مالکیت داده از project به term نیاز است. تا آن زمان کپی فقط صریح، نه پنهانی.
- محدودیت ساعتی فعلی روی slotهاست. از ساعت فرضی یا گردکردن رو به بیرون استفاده نکنید؛ بازه خارج از گرید با پیام و گزینه‌های معتبر رد شود. اتاق غیرفعال/نوع بایگانی‌شده نباید تاریخچه را حذف کند. انتشار عمومی، اعلان پیامکی، فرم‌ساز قید دلخواه و دادهٔ گلستان جزو این تغییر نیستند.