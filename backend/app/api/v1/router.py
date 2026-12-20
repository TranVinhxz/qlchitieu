from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    auth,
    budgets,
    food_products,
    meal_plans,
    receipts,
    recipes,
    reports,
    transactions,
    users,
    wallets,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(wallets.router)
api_router.include_router(wallets.transfer_router)
api_router.include_router(transactions.router)
api_router.include_router(budgets.router)
api_router.include_router(reports.router)
api_router.include_router(ai.router)
api_router.include_router(food_products.router)
api_router.include_router(recipes.router)
api_router.include_router(meal_plans.router)
api_router.include_router(receipts.router)
