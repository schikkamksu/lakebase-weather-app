# weather_client.py
import requests
from datetime import datetime

NWS_BASE_URL = "https://api.weather.gov"
USER_AGENT = "(my-weather-app.com, contact@my-weather-app.com)"

class WeatherClient:
    def __init__(self):
        self.headers = {"User-Agent": USER_AGENT, "Accept": "application/geo+json"}

    def resolve_location(self, location_str: str):
        """Resolves a city/state string or lat,lon pair into coordinates and grid metadata."""
        # Simple hardcoded resolver map or coordinate parser for bootcamp demonstration
        location_mapping = {
            "Chicago, IL": (41.8781, -87.6298),
            "Austin, TX": (30.2672, -97.7431),
            "New York, NY": (40.7128, -74.0060),
        }
        
        if location_str in location_mapping:
            lat, lon = location_mapping[location_str]
        else:
            try:
                parts = location_str.split(",")
                lat, lon = float(parts[0].strip()), float(parts[1].strip())
            except Exception:
                raise ValueError(f"Could not resolve location: {location_str}")

        # Call NWS /points endpoint
        url = f"{NWS_BASE_URL}/points/{lat},{lon}"
        resp = requests.get(url, headers=self.headers)
        resp.raise_for_status()
        data = resp.json()
        props = data.get("properties", {})
        
        return {
            "location": location_str,
            "lat": lat,
            "lon": lon,
            "office": props.get("gridId"),
            "gridX": props.get("gridX"),
            "gridY": props.get("gridY"),
            "forecast_url": props.get("forecast")
        }

    def fetch_documents(self, locations: list, limit: int = 50):
        documents = []
        for loc_str in locations:
            try:
                grid_meta = self.resolve_location(loc_str)
                
                # 1. Fetch Forecast narrative items
                if grid_meta["forecast_url"]:
                    f_resp = requests.get(grid_meta["forecast_url"], headers=self.headers)
                    if f_resp.status_code == 200:
                        periods = f_resp.json().get("properties", {}).get("periods", [])
                        for period in periods[:limit]:
                            doc_id = f"fcst-{grid_meta['office']}-{grid_meta['gridX']}-{grid_meta['gridY']}-{period.get('number')}"
                            documents.append({
                                "id": doc_id,
                                "location": loc_str,
                                "source_type": "forecast",
                                "headline": f"{period.get('name')} Forecast: {period.get('shortForecast')}",
                                "narrative_text": period.get("detailedForecast"),
                                "issued_at": datetime.utcnow(),
                                "payload": period,
                                "synced_at": datetime.utcnow()
                            })

                # 2. Fetch Active Alerts for the region office area
                office = grid_meta["office"]
                if office:
                    alerts_url = f"{NWS_BASE_URL}/alerts/active?area={office[:2]}" # State abbreviation
                    a_resp = requests.get(alerts_url, headers=self.headers)
                    if a_resp.status_code == 200:
                        features = a_resp.json().get("features", [])
                        for feature in features[:limit]:
                            props = feature.get("properties", {})
                            doc_id = f"alert-{props.get('id')}"
                            desc = f"{props.get('description', '')}\n\nInstruction: {props.get('instruction', '')}"
                            documents.append({
                                "id": doc_id,
                                "location": loc_str,
                                "source_type": "alert",
                                "headline": props.get("headline") or props.get("event"),
                                "narrative_text": desc.strip(),
                                "issued_at": props.get("effective") or datetime.utcnow(),
                                "payload": feature,
                                "synced_at": datetime.utcnow()
                            })
            except Exception as e:
                print(f"Error fetching data for {loc_str}: {e}")
                
        return documents[:limit]