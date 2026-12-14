from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.database.Database import Database
from app.dto.UserResponse import UserResponse
from app.mail.OrderMailService import OrderMailService
from app.repository.CeremonialOrderRepository import CeremonialOrderRepository
from app.repository.OrderRepository import OrderRepository
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.service.CeremonialOrderService import CeremonialOrderService
from app.service.OrderService import OrderService
from app.service.ProductService import ProductService
from app.service.UserService import UserService


@lru_cache(maxsize=1)
def get_database() -> Database:
    return Database()


DatabaseDep = Annotated[Database, Depends(get_database)]


def get_order_mail_service() -> OrderMailService:
    return OrderMailService()


OrderMailServiceDep = Annotated[OrderMailService, Depends(get_order_mail_service)]


def get_product_service(database: DatabaseDep) -> ProductService:
    return ProductService(ProductRepository(database))


ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]


def get_order_service(database: DatabaseDep) -> OrderService:
    return OrderService(OrderRepository(database))


OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]


def get_ceremonial_order_service(database: DatabaseDep) -> CeremonialOrderService:
    return CeremonialOrderService(CeremonialOrderRepository(database))


CeremonialOrderServiceDep = Annotated[
    CeremonialOrderService, Depends(get_ceremonial_order_service)
]

security = HTTPBasic(realm="admin")
BasicCredentialsDep = Annotated[HTTPBasicCredentials, Depends(security)]


def get_user_service(database: DatabaseDep) -> UserService:
    return UserService(UserRepository(database))


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


def get_current_admin(
    credentials: BasicCredentialsDep, service: UserServiceDep
) -> UserResponse:
    return service.authenticate(credentials.username, credentials.password)


CurrentAdminDep = Annotated[UserResponse, Depends(get_current_admin)]
