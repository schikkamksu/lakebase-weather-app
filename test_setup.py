"""Test script to validate Weather App setup without running Flask server

Run this script to validate all components before deployment.
Note: Requires compute to be running.
"""
import sys
sys.path.insert(0, '/Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app')

print("="*60)
print("Weather App Configuration Test")
print("="*60)
print("\nNote: Ensure dependencies are installed first.")
print("If not, run: %pip install flask psycopg2-binary sentence-transformers requests databricks-sdk")
print("="*60)

# Test 1: Import dependencies
print("\n1. Testing imports...")
try:
    from lakebase import run_query
    from weather_client import NWSWeatherClient
    from flask import Flask
    print("   ✓ All imports successful")
except Exception as e:
    print(f"   ✗ Import failed: {e}")
    sys.exit(1)

# Test 2: Check database connection
print("\n2. Testing database connection...")
try:
    result = run_query("SELECT COUNT(*) as count FROM weather_documents;")
    doc_count = result[0]['count']
    print(f"   ✓ Connected to database")
    print(f"   ✓ Found {doc_count} weather documents")
except Exception as e:
    print(f"   ✗ Database connection failed: {e}")
    sys.exit(1)

# Test 3: Check NWS API client
print("\n3. Testing NWS API client...")
try:
    client = NWSWeatherClient()
    print("   ✓ NWS client initialized")
except Exception as e:
    print(f"   ✗ NWS client failed: {e}")
    sys.exit(1)

print("\n" + "="*60)
print("✅ All tests passed! App is ready for deployment")
print("="*60)
print("\nTo deploy as Databricks App:")
print("  databricks apps create weather-app --source-path ./lakebase-weather-app")
