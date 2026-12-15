import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client[os.getenv("MONGO_DB", "support_tickets_db")]
tickets_col = db["tickets"]
import_runs_col = db["import_runs"]
