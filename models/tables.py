import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import create_engine, MetaData, Table, Integer, String, \
    Column, DateTime, ForeignKey, Numeric, SmallInteger, Sequence
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
import config
Base = declarative_base()

class Rider(Base):
    __tablename__ = "rider"
    user_id = sa.Column(sa.BigInteger, primary_key=True, index=True)
    username = sa.Column(sa.String, primary_key=False, index=True)
    balance = sa.Column(sa.BigInteger)
    status = sa.Column(sa.Boolean)

class Car(Base):
    __tablename__ = "cars"
    id = sa.Column(Sequence('id'), primary_key=False, index=True)
    number = sa.Column(sa.String, primary_key=True, index=True)
    consumption = sa.Column(sa.SmallInteger, primary_key=False, index=True)
    mileage = sa.Column(sa.BigInteger, primary_key=False, index=True)
    eto = sa.Column(sa.Boolean, index=True)

class Tracking(Base):
    __tablename__ = "tracking"
    id = sa.Column(Sequence('id_track'), primary_key=True, index=True)
    user_id = sa.Column(sa.BigInteger)
    customer = sa.Column(sa.String)
    time = sa.Column(sa.String)
    water = sa.Column(sa.String)
    gur = sa.Column(sa.String)
    gas = sa.Column(sa.String)
    mileage = sa.Column(sa.String)
    track = sa.Column(sa.String)
    number = sa.Column(sa.SmallInteger)
    oil = sa.Column(sa.String)
    status = sa.Column(sa.String)
    salary = sa.Column(sa.BigInteger)
    time_start = sa.Column(sa.String)
    time_end = sa.Column(sa.String)
    id_worker = sa.Column(sa.BigInteger)

class Message(Base):
    __tablename__ = 'message'
    id = sa.Column(Sequence('id_message'), primary_key=True, index=True)
    user_id = sa.Column(sa.BigInteger)
    text = sa.Column(sa.Text)
    status = sa.Column(sa.String)

class Shift(Base):
    __tablename__ = 'shift'
    id = sa.Column(Sequence('id_shift'), primary_key=True, index=True)
    start_time = sa.Column(sa.String)
    mileage = sa.Column(sa.BigInteger)
    end_time = sa.Column(sa.String)
    user_id = sa.Column(sa.BigInteger)



