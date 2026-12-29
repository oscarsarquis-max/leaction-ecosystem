"""Modelos de domínio da Loja de Pães."""

from app.db.base import Base
from app.models.accompaniments import AccompanimentItem
from app.models.baker_library import (
    GigioCreditOperation,
    GigioUsageEvent,
    HubAuthorizationCache,
    HubPlansEvent,
)
from app.models.admin import (
    AdminAccount,
    AdminActivationDispatch,
    AdminActivationToken,
    AdminLoginAttempt,
    AdminSession,
)
from app.models.catalog import (
    Allergen,
    BreadShape,
    DoughAllergen,
    DoughIngredientCompatibility,
    DoughShapeCompatibility,
    DoughType,
    Ingredient,
    IngredientAllergen,
    PairingTip,
)
from app.models.content import Article, InspirationPost
from app.models.customers import CustomerAccount, CustomerChallenge, CustomerSession
from app.models.date_requests import DateRequest, DateRequestEvent
from app.models.gigio import GigioEditorialNote, GigioPairingReference
from app.models.email_outbox import EmailOutbox
from app.models.managerial import (
    AdminPushSubscription,
    ManagerialExclusion,
    OpsChannelSetting,
    OpsOwnerAlert,
    OpsPushDelivery,
)
from app.models.house_fidelity import (
    HouseFidelityAdjustment,
    HouseFidelityCampaign,
    HouseFidelityCredit,
    HouseFidelityEnrollment,
    HouseFidelityEvent,
    HouseFidelityRuleChange,
)
from app.models.orders import (
    Order,
    OrderInternalNote,
    OrderItem,
    OrderItemAdaptation,
    OrderItemAdaptationEvent,
    OrderItemIngredient,
    OrderStatusHistory,
)
from app.models.network import NetworkRateHit
from app.models.payments import PaymentIntegrationEvent, PaymentRecord
from app.models.production import FulfillmentSlot, ProductionBatch, ProductionBatchDoughLimit
from app.models.products import (
    MediaAsset,
    Product,
    ProductEvent,
    ProductIngredient,
    ProductVariant,
    ShowcaseSlot,
)
from app.models.week_recipes import WeekRecipe, WeekRecipeBread, WeekRecipeIngredient, WeekRecipeStep
from app.models.schedule import (
    RecipeBase,
    ScheduleClosure,
    ScheduleClosureEvent,
    ScheduleDateOverride,
    ScheduleEligibleBase,
    ScheduleSettings,
    ScheduleWeekOverride,
)

__all__ = [
    "AccompanimentItem",
    "AdminAccount",
    "AdminActivationDispatch",
    "AdminActivationToken",
    "AdminLoginAttempt",
    "AdminSession",
    "Allergen",
    "Article",
    "Base",
    "BreadShape",
    "DoughAllergen",
    "DoughIngredientCompatibility",
    "DoughShapeCompatibility",
    "DoughType",
    "CustomerAccount",
    "CustomerChallenge",
    "CustomerSession",
    "DateRequest",
    "DateRequestEvent",
    "EmailOutbox",
    "ManagerialExclusion",
    "AdminPushSubscription",
    "OpsChannelSetting",
    "OpsOwnerAlert",
    "OpsPushDelivery",
    "HouseFidelityAdjustment",
    "HouseFidelityCampaign",
    "HouseFidelityCredit",
    "HouseFidelityEnrollment",
    "HouseFidelityEvent",
    "HouseFidelityRuleChange",
    "FulfillmentSlot",
    "GigioEditorialNote",
    "GigioPairingReference",
    "GigioCreditOperation",
    "GigioUsageEvent",
    "HubAuthorizationCache",
    "HubPlansEvent",
    "Ingredient",
    "IngredientAllergen",
    "InspirationPost",
    "Order",
    "OrderInternalNote",
    "OrderItem",
    "OrderItemAdaptation",
    "OrderItemAdaptationEvent",
    "OrderItemIngredient",
    "OrderStatusHistory",
    "PairingTip",
    "NetworkRateHit",
    "PaymentIntegrationEvent",
    "PaymentRecord",
    "ProductionBatch",
    "ProductionBatchDoughLimit",
    "MediaAsset",
    "Product",
    "ProductEvent",
    "ProductIngredient",
    "ProductVariant",
    "ShowcaseSlot",
    "RecipeBase",
    "ScheduleClosure",
    "ScheduleClosureEvent",
    "ScheduleDateOverride",
    "ScheduleEligibleBase",
    "ScheduleSettings",
    "ScheduleWeekOverride",
    "WeekRecipe",
    "WeekRecipeBread",
    "WeekRecipeIngredient",
    "WeekRecipeStep",
]
