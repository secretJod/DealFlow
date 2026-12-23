from semantic_router import Route
from semantic_router.routers import SemanticRouter
from typing import Any, List

from semantic_router.encoders.base import DenseEncoder
from semantic_router.index import LocalIndex

# Define the "Buying" intent (Talks to Django Inventory)
# ai_service/router.py


# Utterances are written to cover how people actually phrase each intent.
# They are deliberately NOT copied from evals/intent_labels.json, so the eval
# (python -m evals.eval_intents) measures generalisation, not memorisation.

# BUY: the user wants to find / see / buy something from our inventory.
product_route = Route(
    name="product_search",
    utterances=[
        "show me phones",
        "show me laptops under 30000",
        "show me bikes in Pune",
        "do you have a washing machine",
        "do you have any chairs for sale",
        "do you sell cameras",
        "have you got any iPads",
        "is there a microwave available",
        "is this item still available",
        "I am looking for a desk",
        "I'm searching for a used car",
        "I want to buy a mobile phone",
        "I need a cheap fridge",
        "find me a mattress",
        "can I buy a TV here",
        "what furniture do you have",
        "what items are available near me",
        "list all the phones",
        "browse electronics",
        "any good deals on headphones",
        "recommend a bicycle under 10k",
        "I want a second hand bed",
        "anything for my living room",
        "which laptops are in stock",
    ],
    score_threshold=0.65,  # tuned for fastembed (CLS pooling) on the labelled set
)

# SELL: the user owns something and wants to sell it or know what it is worth.
sell_route = Route(
    name="selling_help",
    utterances=[
        "sell my phone",
        "I want to sell my laptop",
        "I want to sell my old bike",
        "how do I sell something here",
        "how can I post an ad for my chair",
        "I want to list my TV for sale",
        "how much is my phone worth",
        "what is my car worth",
        "what price should I ask for my sofa",
        "what should I charge for my used watch",
        "how much should I sell my camera for",
        "how much money can I get for my tablet",
        "suggest a price for my bicycle",
        "help me value my guitar",
        "is this a good price for my old laptop",
        "what is the resale value of my headphones",
        "appraise my furniture",
        "give me a price estimate for selling my fridge",
        "I'm getting rid of my old desk",
        "price my used iPhone",
    ],
    score_threshold=0.65,  # tuned for fastembed (CLS pooling) on the labelled set
)

# SUPPORT: platform policy questions (shipping, returns, refunds, contact).
policy_route = Route(
    name="policy_search",
    utterances=[
        "what is your return policy",
        "can I return an item",
        "how do I return a product",
        "how many days do I have to send it back",
        "do you offer refunds",
        "how do I get a refund",
        "how long does shipping take",
        "when will my order be delivered",
        "how much does delivery cost",
        "do you deliver to my city",
        "where is my order",
        "is there a warranty",
        "what if the product arrives damaged",
        "how can I contact support",
        "how do I talk to customer service",
        "what payment methods do you accept",
        "is it safe to pay on DealFlow",
    ],
    score_threshold=0.65,  # tuned for fastembed (CLS pooling) on the labelled set
)

# Initialize the Brain
# bge-small (same model as listing search, #17) separates buy vs sell phrasing far better
# than the all-MiniLM-L6-v2 default. Override with ROUTER_ENCODER_MODEL.
import os
class FastEmbedDenseEncoder(DenseEncoder):
    """bge-small via fastembed (ONNX Runtime, no torch) for semantic-router.

    semantic-router's own FastEmbedEncoder pins fastembed<0.4, so this is a minimal
    encoder on its base class using fastembed 0.10 (shared with the re-ranker)."""

    name: str = "BAAI/bge-small-en-v1.5"
    type: str = "fastembed"
    _model: Any = None

    def __init__(self, **data):
        super().__init__(**data)
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=self.name, cache_dir=os.getenv("FASTEMBED_CACHE_DIR") or os.getenv("FASTEMBED_CACHE_PATH") or None)

    def __call__(self, docs: List[Any]) -> List[List[float]]:
        return [vector.tolist() for vector in self._model.embed([str(d) for d in docs])]


encoder = FastEmbedDenseEncoder(name=os.getenv("ROUTER_ENCODER_MODEL", "BAAI/bge-small-en-v1.5"))
idx = LocalIndex()
routes = [product_route, sell_route, policy_route]  
rl = SemanticRouter(encoder=encoder, routes=routes,index=idx,auto_sync="local")
if not rl.index.is_ready():
    
    pass 

from intent_rules import disambiguate  # buy/sell tie-breaker (fast, unit-tested)


def get_intent(query):
    try:
        # Check if index is ready before calling
        if rl.index.is_ready():
            result = rl(query)
            return disambiguate(query, result.name if result else None)
        else:
            print("⚠️ Router Index still warming up...")
            return None
    except Exception as e:
        print(f"Router Error: {e}")
        return None
