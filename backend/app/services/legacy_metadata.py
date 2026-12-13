"""Frozen SQLModel.create_all schema from 094a016 (before room kinds).

Never derive the adoption contract from the current application's models.
Client-side defaults and relationships do not participate in DDL.
"""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
)

metadata = MetaData()
Table(
    'faculty', metadata,
    Column('id', Integer, primary_key=True),
    Column('name', String, nullable=False, index=True),
    Column('code', String, nullable=False, index=True, unique=True),
)
Table(
    'term', metadata,
    Column('id', Integer, primary_key=True),
    Column('code', String, nullable=False, index=True, unique=True),
    Column('year', Integer, nullable=False),
    Column('semester', Enum('FIRST', 'SECOND', name='semestertype'), nullable=False),
    Column('start_date', Date, nullable=False),
    Column('end_date', Date, nullable=False),
    Column('total_weeks', Integer, nullable=False),
    Column('is_active', Boolean, nullable=False),
    Column('created_at', DateTime(timezone=True), nullable=False),
)
Table(
    'timeslot', metadata,
    Column('id', Integer, primary_key=True),
    Column('day_of_week', Integer, nullable=False),
    Column('ordinal', Integer, nullable=False),
    Column('start_time', String, nullable=False),
    Column('end_time', String, nullable=False),
    Column('weight', Integer, nullable=False),
)
Table(
    'classroom', metadata,
    Column('id', Integer, primary_key=True),
    Column('name', String, nullable=False, index=True),
    Column('code', String, nullable=False, index=True, unique=True),
    Column('building', String, nullable=False),
    Column('faculty_id', Integer, ForeignKey('faculty.id'), index=True),
    Column('capacity', Integer, nullable=False),
    Column('type', Enum('NORMAL', 'COMPUTER_SITE', 'LAB', 'WORKSHOP', 'GALLERY', name='roomtype'), nullable=False),
    Column('is_active', Boolean, nullable=False),
)
Table(
    'course', metadata,
    Column('id', Integer, primary_key=True),
    Column('code', String, nullable=False, index=True, unique=True),
    Column('name', String, nullable=False, index=True),
    Column('units', Integer, nullable=False),
    Column('units_practical', Integer, nullable=False),
    Column('required_room_type', Enum('NORMAL', 'COMPUTER_SITE', 'LAB', 'WORKSHOP', 'GALLERY', name='roomtype'), nullable=False),
    Column('min_population', Integer, nullable=False),
    Column('max_population', Integer, nullable=False),
    Column('department', String, nullable=False, index=True),
    Column('faculty_id', Integer, ForeignKey('faculty.id')),
)
Table(
    'program', metadata,
    Column('id', Integer, primary_key=True),
    Column('name', String, nullable=False, index=True),
    Column('code', String, nullable=False, index=True),
    Column('faculty_id', Integer, ForeignKey('faculty.id'), nullable=False, index=True),
    Column('degree', Enum('ASSOCIATE', 'BACHELOR', 'MASTER', 'PHD', name='degree'), nullable=False),
    Column('duration_semesters', Integer, nullable=False),
)
Table(
    'project', metadata,
    Column('id', Integer, primary_key=True),
    Column('name', String, nullable=False),
    Column('term_id', Integer, ForeignKey('term.id'), nullable=False, index=True),
    Column('description', String, nullable=False),
    Column('is_active', Boolean, nullable=False),
    Column('created_at', DateTime(timezone=True), nullable=False),
)
Table(
    'teacher', metadata,
    Column('id', Integer, primary_key=True),
    Column('first_name', String, nullable=False, index=True),
    Column('last_name', String, nullable=False, index=True),
    Column('name', String, nullable=False, index=True),
    Column('code', String, index=True, unique=True),
    Column('national_code', String, index=True, unique=True),
    Column('department', String, nullable=False, index=True),
    Column('faculty_id', Integer, ForeignKey('faculty.id')),
    Column('max_sessions_per_week', Integer, nullable=False),
    Column('is_active', Boolean, nullable=False),
    Column('created_at', DateTime(timezone=True), nullable=False),
)
Table(
    'term_holiday', metadata,
    Column('id', Integer, primary_key=True),
    Column('term_id', Integer, ForeignKey('term.id'), nullable=False, index=True),
    Column('holiday_date', Date, nullable=False),
    Column('title', String, nullable=False),
)
Table(
    'app_user', metadata,
    Column('id', Integer, primary_key=True),
    Column('username', String, nullable=False, index=True, unique=True),
    Column('password_hash', String, nullable=False),
    Column('display_name', String, nullable=False),
    Column('role', Enum('EDUCATION_ADMIN', 'DEPARTMENT_HEAD', 'TEACHER', 'DEPARTMENT_EXPERT', 'SCHEDULER', name='role'), nullable=False),
    Column('faculty_id', Integer, ForeignKey('faculty.id')),
    Column('department', String, nullable=False, index=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), index=True),
    Column('is_active', Boolean, nullable=False),
    Column('must_change_password', Boolean, nullable=False),
    Column('created_at', DateTime(timezone=True), nullable=False),
)
Table(
    'classroom_unavailability', metadata,
    Column('id', Integer, primary_key=True),
    Column('classroom_id', Integer, ForeignKey('classroom.id'), nullable=False, index=True),
    Column('timeslot_id', Integer, ForeignKey('timeslot.id'), nullable=False, index=True),
    Column('reason', String, nullable=False),
)
Table(
    'curriculum', metadata,
    Column('id', Integer, primary_key=True),
    Column('program_id', Integer, ForeignKey('program.id'), nullable=False, index=True),
    Column('course_id', Integer, ForeignKey('course.id'), nullable=False, index=True),
    Column('semester_no', Integer, nullable=False),
    Column('is_required', Boolean, nullable=False),
)
Table(
    'project_room', metadata,
    Column('project_id', Integer, ForeignKey('project.id'), primary_key=True),
    Column('classroom_id', Integer, ForeignKey('classroom.id'), primary_key=True),
    Column('is_active', Boolean, nullable=False),
    Column('note', String, nullable=False),
)
Table(
    'project_teacher', metadata,
    Column('project_id', Integer, ForeignKey('project.id'), primary_key=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), primary_key=True),
    Column('max_sessions_per_week', Integer),
    Column('note', String, nullable=False),
)
Table(
    'section', metadata,
    Column('id', Integer, primary_key=True),
    Column('project_id', Integer, ForeignKey('project.id'), nullable=False, index=True),
    Column('course_id', Integer, ForeignKey('course.id'), nullable=False, index=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), index=True),
    Column('code', String, nullable=False),
    Column('population', Integer, nullable=False),
    Column('meetings_override', Integer),
    Column('required_room_type', Enum('NORMAL', 'COMPUTER_SITE', 'LAB', 'WORKSHOP', 'GALLERY', name='roomtype')),
    Column('week_parity', Enum('BOTH', 'ODD', 'EVEN', name='weekparity'), nullable=False),
    Column('is_schedulable', Boolean, nullable=False),
    Column('notes', String, nullable=False),
)
Table(
    'solver_run', metadata,
    Column('id', Integer, primary_key=True),
    Column('project_id', Integer, ForeignKey('project.id'), nullable=False, index=True),
    Column('run_id', String, nullable=False, index=True, unique=True),
    Column('status', String, nullable=False),
    Column('stage', String, nullable=False),
    Column('progress', Float, nullable=False),
    Column('message', String, nullable=False),
    Column('config_json', String, nullable=False),
    Column('goal_json', String, nullable=False),
    Column('metrics_json', String, nullable=False),
    Column('started_at', DateTime(timezone=True), nullable=False),
    Column('finished_at', DateTime(timezone=True)),
)
Table(
    'studentgroup', metadata,
    Column('id', Integer, primary_key=True),
    Column('name', String, nullable=False, index=True),
    Column('code', String, nullable=False, index=True, unique=True),
    Column('program_id', Integer, ForeignKey('program.id'), nullable=False, index=True),
    Column('entry_year', Integer, nullable=False),
    Column('entry_semester', Integer, nullable=False),
    Column('current_semester', Integer, nullable=False),
    Column('population', Integer, nullable=False),
    Column('allowed_days', String),
)
Table(
    'teacher_availability', metadata,
    Column('id', Integer, primary_key=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), nullable=False, index=True),
    Column('project_id', Integer, ForeignKey('project.id'), nullable=False, index=True),
    Column('day_of_week', Integer, nullable=False),
    Column('start_ordinal', Integer, nullable=False),
    Column('end_ordinal', Integer, nullable=False),
)
Table(
    'teacher_course', metadata,
    Column('project_id', Integer, ForeignKey('project.id'), primary_key=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), primary_key=True, index=True),
    Column('course_id', Integer, ForeignKey('course.id'), primary_key=True, index=True),
)
Table(
    'assignment', metadata,
    Column('id', Integer, primary_key=True),
    Column('run_id', String, nullable=False, index=True),
    Column('section_id', Integer, ForeignKey('section.id'), nullable=False, index=True),
    Column('meeting_index', Integer, nullable=False),
    Column('timeslot_id', Integer, ForeignKey('timeslot.id'), nullable=False),
    Column('room_id', Integer, ForeignKey('classroom.id'), nullable=False),
)
Table(
    'cohort_course', metadata,
    Column('id', Integer, primary_key=True),
    Column('project_id', Integer, ForeignKey('project.id'), nullable=False, index=True),
    Column('group_id', Integer, ForeignKey('studentgroup.id'), nullable=False, index=True),
    Column('course_id', Integer, ForeignKey('course.id'), nullable=False, index=True),
    Column('teacher_id', Integer, ForeignKey('teacher.id'), index=True),
    Column('population', Integer, nullable=False),
)
Table(
    'project_cohort', metadata,
    Column('project_id', Integer, ForeignKey('project.id'), primary_key=True),
    Column('group_id', Integer, ForeignKey('studentgroup.id'), primary_key=True),
    Column('population', Integer, nullable=False),
    Column('note', String, nullable=False),
)
Table(
    'section_group', metadata,
    Column('section_id', Integer, ForeignKey('section.id'), primary_key=True),
    Column('group_id', Integer, ForeignKey('studentgroup.id'), primary_key=True),
)
Table(
    'term_course', metadata,
    Column('project_id', Integer, ForeignKey('project.id'), primary_key=True),
    Column('course_id', Integer, ForeignKey('course.id'), primary_key=True, index=True),
    Column('selected_by', Integer, ForeignKey('app_user.id')),
    Column('updated_at', DateTime(timezone=True), nullable=False),
)
Table(
    'unassigned_session', metadata,
    Column('id', Integer, primary_key=True),
    Column('run_id', String, nullable=False, index=True),
    Column('section_id', Integer, ForeignKey('section.id'), nullable=False, index=True),
    Column('meeting_index', Integer, nullable=False),
    Column('reason', String, nullable=False),
)
Table(
    'user_program', metadata,
    Column('user_id', Integer, ForeignKey('app_user.id'), primary_key=True),
    Column('program_id', Integer, ForeignKey('program.id'), primary_key=True, index=True),
)
