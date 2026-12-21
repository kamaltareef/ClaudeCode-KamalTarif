# מפה: מה קורה מ-`roombook book` ועד שההזמנה נשמרת

## הזרימה

| # | קובץ | שורות | מה קורה |
|---|------|-------|---------|
| 1 | `src/roombook/cli.py` | 38–43 | הגדרת תת-הפקודה `book` (`--room`, `--student`, `--start`, `--end`, `--group`) |
| 2 | `src/roombook/cli.py` | 51–52 | `parse_args`, ובניית `BookingService(JsonStore(args.data))` |
| 3 | `src/roombook/cli.py` | 64–71 | המרת `--start` ו-`--end` ל-`datetime`, וקריאה ל-`svc.create_booking` |
| 4 | `src/roombook/service.py` | 45 | `self.room(room_id)`. אם אין חדר כזה נזרק `UnknownRoom` (שורות 30–34) |
| 5 | `src/roombook/store.py` | 32–40 | טעינת `data/rooms.json` ו-`data/bookings.json` |
| 6 | `src/roombook/service.py` | 47–54 | יצירת `Booking` עם מזהה `uuid4().hex[:8]` |
| 7 | `src/roombook/rules.py` | 41–85 | `validate_booking` מחזיר רשימת קודי שגיאה (R1–R5) |
| 8 | `src/roombook/service.py` | 56–57 | אם יש שגיאות נזרק `BookingError` ושום דבר לא נשמר |
| 9 | `src/roombook/service.py` | 58–59 | `existing.append(booking)` ואז `store.save_bookings(existing)` |
| 10 | `src/roombook/store.py` | 42–46 | `to_dict` לכל הזמנה, וכתיבת כל הרשימה מחדש ל-`data/bookings.json` |
| 11 | `src/roombook/cli.py` | 72 | הדפסת `Booked: <id> \| <room> \| <dd/mm HH:MM-HH:MM>`, קוד יציאה 0 |

## הכללים ב-`validate_booking`

| כלל | שורות ב-`rules.py` | קוד שגיאה |
|-----|-------------------|-----------|
| R1 שעות פתיחה (שבת סגור, 08:00–22:00, אותו יום) | 52–59 | `OUTSIDE_HOURS` |
| R2 משך 30–180 דקות | 62–63 | `BAD_LENGTH` |
| R2 התחלה וסיום על :00 או :30 | 64–65 | `NOT_ON_SLOT` |
| R3 אין חפיפה באותו חדר | 69–74 | `OVERLAP` |
| R4 עד 2 הזמנות פעילות לסטודנט ביום | 76–79 | `DAILY_LIMIT` |
| R5 גודל קבוצה לא מעל הקיבולת | 81–83 | `OVER_CAPACITY` |

הפונקציה אוספת את כל השגיאות ולא עוצרת בראשונה.

## מסלול כישלון (`cli.py` 75–81)

- `BookingError`: שורת `Error <CODE>: <message>` ל-stderr לכל קוד (המילון `MESSAGES`, שורות 12–19), קוד יציאה 2.
- `UnknownRoom`: `no such room: ...` ל-stderr, קוד יציאה 2.

## נקודות לשים לב אליהן

- **שמירה לא אטומית** (`store.py:46`): כל הקובץ נכתב מחדש, בלי נעילה ובלי קובץ זמני. שני תהליכים במקביל יכולים לדרוס זה את זה. ראו `docs/adr/0001-json-file-storage.md`.
- **הזמנות צמודות נחסמות** (`rules.py:34`): `overlaps` משתמש ב-`<=` משני הצדדים, כך שסיום ב-12:00 והתחלה ב-12:00 נחשבים חפיפה. כנראה קשור ל-`docs/issues/001-back-to-back.md` (לא נבדק).
- **כפילות קטנה** (`service.py:53,55`): `group_size` מועבר גם בתוך `Booking` וגם כארגומנט ל-`validate_booking`. אין השפעה על ההתנהגות.
