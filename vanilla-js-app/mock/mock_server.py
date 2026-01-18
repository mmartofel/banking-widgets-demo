import uuid
import json
import os
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, HTTPException, Header, Depends, Body, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# --- Configuration ---
app = FastAPI(title="BANKSapi Mock Backend", version="2.0.0")

# Allow CORS so your frontend (e.g., localhost:8080) can communicate with this mock
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust this to your frontend URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- In-Memory Database (Mock Data) ---
# In a real scenario or if required, replace these with Postgres queries.
MOCK_PROVIDERS = [
    {
        "id": "00000000-0000-0000-0000-000000000001",
        "name": "Demo Bank A",
        "bic": "DEMOAA55",
        "blz": "12345678",
        "group": "sparkassen",
        "logoUrl": "https://dummyimage.com/100x100/000/fff&text=Bank+A"
    },
    {
        "id": "00000000-0000-0000-0000-000000000002",
        "name": "Test Bank B",
        "bic": "TESTBB55",
        "blz": "87654321",
        "group": "genossenschaftsbanken",
        "logoUrl": "https://dummyimage.com/100x100/000/fff&text=Bank+B"
    }
]

# Stores created users and their bank accesses
# Structure: { username: { "id": str, "accesses": [ ... ] } }
MOCK_DB: Dict[str, Dict[str, Any]] = {}

# --- Pydantic Models ---

class TokenRequest(BaseModel):
    grant_type: str
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    scope: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    scope: Optional[str] = None

class Provider(BaseModel):
    id: str
    name: str
    bic: Optional[str] = None
    blz: Optional[str] = None
    group: Optional[str] = None
    logoUrl: Optional[str] = None

class ProviderResponse(BaseModel):
    data: List[Provider]

class CreateUserRequest(BaseModel):
    username: str
    firstname: str
    lastname: str
    password: str

# --- Helpers ---

def get_current_user_context(authorization: str = Header(None)):
    """
    Simulates token validation. 
    In a real app, this decodes the JWT. Here we just strip 'Bearer '.
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization Header")
    token = authorization.replace("Bearer ", "")
    # For mocking, we assume the token is the username or a simple mapping
    # If using client_credentials, you might map this differently.
    return token

# --- Endpoints ---

@app.get("/")
def health_check():
    return {"status": "running", "message": "BANKSapi Mock is active"}

# 1. Authentication (OAuth2)
@app.post("/auth/oauth2/token", response_model=TokenResponse)
def create_token(
    grant_type: str = Body(..., embed=True),
    username: Optional[str] = Body(None),
    client_id: Optional[str] = Body(None),
    scope: Optional[str] = Body(None)
):
    """
    Returns a mock access token. 
    Accepts both 'password' (user token) and 'client_credentials' (admin token) flows.
    """
    # Simple logic: create a token that acts as a session key.
    # If password flow, use username as part of the token for identification.
    if grant_type == "password" and username:
        token_value = f"user-token-{username}"
    else:
        token_value = f"client-token-{str(uuid.uuid4())}"

    return {
        "access_token": token_value,
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": scope or "read write"
    }

# 2. Providers (Bank Search)
@app.get("/providers/v2", response_model=ProviderResponse)
def get_providers(q: Optional[str] = None):
    """
    Returns a list of supported banks.
    """
    if q:
        filtered = [p for p in MOCK_PROVIDERS if q.lower() in p['name'].lower() or q in p['blz']]
        return {"data": filtered}
    return {"data": MOCK_PROVIDERS}

# 3. User Management
@app.post("/customer/v2/users")
def create_user(user: CreateUserRequest):
    """
    Creates a new user in the mock DB.
    """
    if user.username in MOCK_DB:
         raise HTTPException(status_code=409, detail="User already exists")
    
    new_user_id = str(uuid.uuid4())
    MOCK_DB[user.username] = {
        "id": new_user_id,
        "details": user.dict(),
        "accesses": []
    }
    return {"id": new_user_id}

# 4. Bank Access (Bankzugaenge)
@app.get("/customer/v2/bankzugaenge")
def get_bank_accesses(authorization: str = Header(...)):
    """
    Returns list of bank accesses for the current user token.
    """
    # Extract username from our simple mock token "user-token-{username}"
    token = authorization.replace("Bearer ", "")
    if not token.startswith("user-token-"):
        # If it's a client token or invalid, just return empty for demo
        return {"data": []}
    
    username = token.replace("user-token-", "")
    user_data = MOCK_DB.get(username)
    
    if not user_data:
        return {"data": []}
        
    return {"data": user_data["accesses"]}

@app.post("/customer/v2/bankzugaenge")
def create_bank_access(
    authorization: str = Header(...),
    providerId: str = Body(..., embed=True),
    credentials: Dict[str, str] = Body(..., embed=True)
):
    """
    Simulates adding a bank account. 
    In the real API, this often triggers an SCA flow or returns an ID to poll.
    Here we immediately create a mock 'access' with a mock 'account'.
    """
    token = authorization.replace("Bearer ", "")
    username = token.replace("user-token-", "")
    
    if username not in MOCK_DB:
         raise HTTPException(status_code=404, detail="User not found")

    # Generate Mock Data
    access_id = str(uuid.uuid4())
    account_id = str(uuid.uuid4())
    
    new_access = {
        "id": access_id,
        "providerId": providerId,
        "status": "ONLINE",
        "created": "2023-01-01T12:00:00Z",
        "bankProducts": [
            {
                "id": account_id,
                "name": "Girokonto",
                "iban": "DE12345678901234567890",
                "balance": 1500.50,
                "currency": "EUR",
                "type": "CHECKING"
            }
        ]
    }
    
    MOCK_DB[username]["accesses"].append(new_access)
    
    return {"id": access_id}

# 5. Transactions (Kontoumsaetze)
# Note: The specific path may vary slightly by API version, checking for access-id
@app.get("/customer/v2/bankzugaenge/{access_id}/kontoumsaetze")
def get_transactions(access_id: str):
    """
    Returns mock transactions for a given access ID.
    """
    # Return static mock data for demo
    return {
        "data": [
            {
                "id": str(uuid.uuid4()),
                "amount": -25.00,
                "currency": "EUR",
                "bookingDate": "2023-10-25",
                "counterpartyName": "Supermarket REWE",
                "usage": "Groceries"
            },
            {
                "id": str(uuid.uuid4()),
                "amount": 2500.00,
                "currency": "EUR",
                "bookingDate": "2023-10-01",
                "counterpartyName": "Employer GmbH",
                "usage": "Salary"
            }
        ]
    }

# --- Load Users from JSON ---
def load_users():
    if not os.path.exists("users.json"):
        return {}
    
    with open("users.json", "r") as f:
        users_list = json.load(f)
    
    # Convert list to the dictionary format our app uses
    # Structure: { username: { "id": uuid, "details": user_obj, "accesses": [] } }
    db = {}
    for user in users_list:
        user_id = str(uuid.uuid4())
        db[user["username"]] = {
            "id": user_id,
            "details": user,
            "accesses": [] # Start with empty bank accesses
        }
    return db

MOCK_DB = load_users()

#--- Run the app ---
# if __name__ == "__main__":
#    uvicorn.run("mock_server:app", host="0.0.0.0", port=8000, reload=True)