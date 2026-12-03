"""SQLAlchemy 模型，字段与 database/schema.sql 十张表一一对应。

为同时兼容 MySQL 8 与 SQLite（本地无 MySQL 时的验证环境），
不用 MySQL 专有类型：ENUM → String，LONGTEXT/JSON → Text。
"""

from app import db


class Dynasty(db.Model):
    __tablename__ = "dynasty"
    dynasty_id = db.Column(db.Integer, primary_key=True)
    dynasty_name = db.Column(db.String(50), nullable=False)
    start_year = db.Column(db.Integer)
    end_year = db.Column(db.Integer)
    description = db.Column(db.Text)


class Person(db.Model):
    __tablename__ = "person"
    person_id = db.Column(db.Integer, primary_key=True)  # CBDB 原生 ID，装载时显式写入
    name = db.Column(db.String(100), nullable=False, index=True)
    courtesy_name = db.Column(db.String(100))
    pseudonym = db.Column(db.String(100))
    gender = db.Column(db.String(20))
    birth_year = db.Column(db.Integer)
    death_year = db.Column(db.Integer)
    dynasty_id = db.Column(db.Integer, db.ForeignKey("dynasty.dynasty_id"), index=True)
    birthplace = db.Column(db.String(200))
    occupation = db.Column(db.String(100))
    biography = db.Column(db.Text)
    source_note = db.Column(db.Text)
    coverage = db.Column(db.String(10), nullable=False, default="full", index=True)

    dynasty = db.relationship("Dynasty")


class PersonCategory(db.Model):
    __tablename__ = "person_category"
    category_id = db.Column(db.Integer, primary_key=True)
    category_name = db.Column(db.String(50), nullable=False, unique=True)
    description = db.Column(db.String(200))


class PersonCategoryMapping(db.Model):
    __tablename__ = "person_category_mapping"
    id = db.Column(db.Integer, primary_key=True)
    person_id = db.Column(db.Integer, db.ForeignKey("person.person_id"),
                          nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("person_category.category_id"),
                            nullable=False)
    source = db.Column(db.String(50))
    confidence = db.Column(db.Float)
    __table_args__ = (db.UniqueConstraint("person_id", "category_id"),)

    category = db.relationship("PersonCategory")


class PersonAlias(db.Model):
    __tablename__ = "person_alias"
    alias_id = db.Column(db.Integer, primary_key=True)
    person_id = db.Column(db.Integer, db.ForeignKey("person.person_id"), nullable=False)
    alias_name = db.Column(db.String(100), nullable=False, index=True)
    alias_type = db.Column(db.String(50))


class Document(db.Model):
    __tablename__ = "document"
    document_id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    author = db.Column(db.String(100))
    dynasty_id = db.Column(db.Integer, db.ForeignKey("dynasty.dynasty_id"))
    document_type = db.Column(db.String(50))
    content = db.Column(db.Text)
    source_url = db.Column(db.String(500))
    upload_time = db.Column(db.DateTime)

    dynasty = db.relationship("Dynasty")


class PersonRelation(db.Model):
    __tablename__ = "person_relation"
    relation_id = db.Column(db.Integer, primary_key=True)
    source_person_id = db.Column(db.Integer, db.ForeignKey("person.person_id"),
                                 nullable=False, index=True)
    target_person_id = db.Column(db.Integer, db.ForeignKey("person.person_id"),
                                 nullable=False, index=True)
    relation_type = db.Column(db.String(50), nullable=False)
    relation_description = db.Column(db.Text)
    start_year = db.Column(db.Integer)
    end_year = db.Column(db.Integer)
    confidence = db.Column(db.Float)
    evidence_text = db.Column(db.Text)
    document_id = db.Column(db.Integer, db.ForeignKey("document.document_id"))

    source = db.relationship("Person", foreign_keys=[source_person_id])
    target = db.relationship("Person", foreign_keys=[target_person_id])


class Event(db.Model):
    __tablename__ = "event"
    event_id = db.Column(db.Integer, primary_key=True)
    event_name = db.Column(db.String(200), nullable=False)
    event_type = db.Column(db.String(20), nullable=False, index=True)
    year = db.Column(db.SmallInteger, index=True)
    year_raw = db.Column(db.String(50))
    location = db.Column(db.String(150))
    description = db.Column(db.Text)
    dynasty_id = db.Column(db.Integer, db.ForeignKey("dynasty.dynasty_id"))
    source_citation = db.Column(db.String(200), nullable=False)
    source_quote = db.Column(db.Text)
    __table_args__ = (db.UniqueConstraint("event_name", "year"),)


class EventParticipant(db.Model):
    __tablename__ = "event_participant"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("event.event_id"), nullable=False)
    person_id = db.Column(db.Integer, db.ForeignKey("person.person_id"),
                          nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)
    __table_args__ = (db.UniqueConstraint("event_id", "person_id", "role"),)

    person = db.relationship("Person")
    event = db.relationship("Event")


class ExtractionRecord(db.Model):
    __tablename__ = "extraction_record"
    record_id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("document.document_id"))
    task_type = db.Column(db.String(50))
    input_text = db.Column(db.Text)
    extracted_result = db.Column(db.Text)  # JSON 字符串
    confidence = db.Column(db.Float)
    review_status = db.Column(db.String(20), default="pending")
    created_at = db.Column(db.DateTime)
