import requests
import sys

try:
    response = requests.post("http://localhost:5000/topics/run")
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
except Exception as e:
    print(f"Error: {e}")
