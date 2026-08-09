import requests
from datetime import datetime
from typing import List, Dict
import hashlib

class NWSWeatherClient:
    """Client to fetch weather data from National Weather Service API"""
    
    BASE_URL = "https://api.weather.gov"
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "(WeatherIntelligenceApp, contact@example.com)",
            "Accept": "application/geo+json"
        })
    
    def get_coordinates(self, location: str) -> tuple:
        """Convert location string to coordinates using geocoding
        For simplicity, using hardcoded coordinates for common cities.
        In production, integrate with a geocoding service.
        """
        # Common US city coordinates (lat, lon)
        city_coords = {
            "chicago, il": (41.8781, -87.6298),
            "austin, tx": (30.2672, -97.7431),
            "seattle, wa": (47.6062, -122.3321),
            "new york, ny": (40.7128, -74.0060),
            "los angeles, ca": (34.0522, -118.2437),
            "miami, fl": (25.7617, -80.1918),
            "denver, co": (39.7392, -104.9903),
            "boston, ma": (42.3601, -71.0589)
        }
        
        location_key = location.lower().strip()
        if location_key in city_coords:
            return city_coords[location_key]
        
        # Default to Chicago if location not found
        print(f"Warning: Location '{location}' not found, defaulting to Chicago")
        return city_coords["chicago, il"]
    
    def fetch_active_alerts(self, lat: float, lon: float) -> List[Dict]:
        """Fetch active weather alerts for a location"""
        try:
            url = f"{self.BASE_URL}/alerts/active?point={lat},{lon}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            alerts = []
            
            for feature in data.get("features", []):
                props = feature.get("properties", {})
                alerts.append({
                    "id": props.get("id"),
                    "event": props.get("event"),
                    "headline": props.get("headline"),
                    "description": props.get("description"),
                    "severity": props.get("severity"),
                    "urgency": props.get("urgency"),
                    "onset": props.get("onset"),
                    "expires": props.get("expires"),
                    "areaDesc": props.get("areaDesc")
                })
            
            return alerts
        
        except Exception as e:
            print(f"Error fetching alerts for {lat},{lon}: {e}")
            return []
    
    def fetch_forecast(self, lat: float, lon: float) -> Dict:
        """Fetch multi-day forecast for a location"""
        try:
            # First, get the grid point
            points_url = f"{self.BASE_URL}/points/{lat},{lon}"
            response = self.session.get(points_url, timeout=10)
            response.raise_for_status()
            
            points_data = response.json()
            forecast_url = points_data.get("properties", {}).get("forecast")
            
            if not forecast_url:
                return {}
            
            # Fetch the forecast
            forecast_response = self.session.get(forecast_url, timeout=10)
            forecast_response.raise_for_status()
            
            forecast_data = forecast_response.json()
            periods = forecast_data.get("properties", {}).get("periods", [])
            
            return {
                "periods": periods,
                "updated": forecast_data.get("properties", {}).get("updated")
            }
        
        except Exception as e:
            print(f"Error fetching forecast for {lat},{lon}: {e}")
            return {}
    
    def normalize_to_documents(self, locations: List[str]) -> List[Dict]:
        """Fetch weather data for multiple locations and normalize to document schema"""
        documents = []
        
        for location in locations:
            lat, lon = self.get_coordinates(location)
            
            # Fetch alerts
            alerts = self.fetch_active_alerts(lat, lon)
            for alert in alerts:
                doc_id = alert.get("id") or self._generate_id(location, "alert", alert.get("onset"))
                
                documents.append({
                    "id": doc_id,
                    "location": location,
                    "source_type": "alert",
                    "headline": alert.get("headline") or alert.get("event"),
                    "narrative_text": alert.get("description") or "",
                    "issued_at": alert.get("onset"),
                    "payload": alert
                })
            
            # Fetch forecast
            forecast = self.fetch_forecast(lat, lon)
            if forecast.get("periods"):
                # Create a document for each forecast period
                for period in forecast["periods"]:
                    doc_id = self._generate_id(location, "forecast", period.get("name"))
                    narrative = f"{period.get('name')}: {period.get('detailedForecast')}"
                    
                    documents.append({
                        "id": doc_id,
                        "location": location,
                        "source_type": "forecast",
                        "headline": period.get("name"),
                        "narrative_text": narrative,
                        "issued_at": forecast.get("updated"),
                        "payload": period
                    })
        
        return documents
    
    def _generate_id(self, location: str, source_type: str, timestamp: str) -> str:
        """Generate a unique document ID"""
        content = f"{location}_{source_type}_{timestamp}_{datetime.utcnow().isoformat()}"
        return hashlib.md5(content.encode()).hexdigest()


if __name__ == "__main__":
    # Test the client
    client = NWSWeatherClient()
    locations = ["Chicago, IL", "Austin, TX"]
    docs = client.normalize_to_documents(locations)
    
    print(f"Fetched {len(docs)} weather documents")
    for doc in docs[:3]:  # Print first 3
        print(f"\n{doc['source_type'].upper()}: {doc['headline']}")
        print(f"Location: {doc['location']}")
        print(f"Text preview: {doc['narrative_text'][:200]}...")