import json
import urllib.request
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent
CACHE_FILE = CACHE_DIR / "na_grid_enrichment.json"

# 1. Curated Major Canadian & Cross-Border HV Transmission Lines
CURATED_LINES = [
    {
        "type": "Feature",
        "properties": {
            "name": "Hydro-Québec 735 kV Northern Bulk Spine (LG-2 to Montreal)",
            "voltage_kv": 735,
            "volt_class": "735",
            "is_hvdc": False,
            "type": "735 kV AC Bulk Transmission",
            "capacity_mw": 16000,
            "operator": "Hydro-Québec TransÉnergie",
            "status": "Operational",
            "description": "Premier 735 kV backbone delivering over 16,000 MW from James Bay hydro complexes to Montreal and Quebec City."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-77.7400, 53.7900], [-77.2000, 52.2000], [-76.5000, 50.1000],
                [-74.8000, 48.2000], [-73.6500, 46.5000], [-73.5800, 45.5000]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Hydro-Québec 735 kV Eastern Spine (Manicouagan to Lévis / Quebec City)",
            "voltage_kv": 735,
            "volt_class": "735",
            "is_hvdc": False,
            "type": "735 kV AC Bulk Transmission",
            "capacity_mw": 7200,
            "operator": "Hydro-Québec TransÉnergie",
            "status": "Operational",
            "description": "Major 735 kV corridor transmitting bulk hydroelectric power from the Manic-Outardes complexes south to Quebec City and Montreal."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-68.7500, 50.6500], [-68.4200, 49.3100], [-69.5500, 48.1500],
                [-70.8500, 47.1200], [-71.1800, 46.7500]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "CHPE — Champlain Hudson Power Express",
            "voltage_kv": 400,
            "volt_class": "345",
            "is_hvdc": True,
            "type": "HVDC Underground & Submarine Cable",
            "capacity_mw": 1250,
            "operator": "Transmission Developers Inc. / Hydro-Québec",
            "status": "Under Construction / Commissioning",
            "description": "339-mile HVDC intertie delivering 1,250 MW of clean Canadian hydro from the Quebec-US border through Lake Champlain and the Hudson River into Astoria, Queens, NYC."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-73.3500, 45.0100], [-73.3600, 44.7500], [-73.4000, 44.4800],
                [-73.4500, 44.0500], [-73.6800, 43.3100], [-73.7500, 42.6500],
                [-73.8500, 42.2500], [-73.9500, 41.7000], [-73.9800, 41.2000],
                [-73.9100, 40.7700]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "NECEC — New England Clean Energy Connect",
            "voltage_kv": 320,
            "volt_class": "345",
            "is_hvdc": True,
            "type": "HVDC Transmission",
            "capacity_mw": 1200,
            "operator": "Avangrid / Central Maine Power / Hydro-Québec",
            "status": "Under Construction",
            "description": "145-mile transmission link bringing 1,200 MW of renewable power from Quebec through western Maine to Lewiston, supplying ISO-NE."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-70.6200, 45.4500], [-70.1800, 45.1500], [-69.8500, 44.8200], [-70.2100, 44.1000]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Great Northern Transmission Line (MB ➔ MN)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Cross-Border Intertie",
            "capacity_mw": 883,
            "operator": "Minnesota Power / Manitoba Hydro",
            "status": "Operational",
            "description": "224-mile 500 kV cross-border line delivering clean Manitoba hydro across the US border in Roseau County south to Grand Rapids, Minnesota."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-96.8500, 49.3500], [-96.0000, 49.0000], [-94.8500, 47.9500], [-93.5200, 47.2300]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Bipole I, II & III HVDC Bulk System (Nelson River ➔ Winnipeg)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": True,
            "type": "±500 kV HVDC Transmission Corridor",
            "capacity_mw": 3800,
            "operator": "Manitoba Hydro",
            "status": "Operational",
            "description": "Tri-line HVDC corridor spanning over 900 km from Nelson River hydro dams in Northern Manitoba south to Dorsey Converter Station near Winnipeg."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-94.2000, 56.5200], [-96.1000, 55.4000], [-98.8000, 53.6000],
                [-99.2000, 51.5000], [-97.4200, 49.9800]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Bruce-to-Milton 500 kV Double Circuit",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Double Circuit",
            "capacity_mw": 6500,
            "operator": "Hydro One Networks",
            "status": "Operational",
            "description": "180 km double-circuit transmission artery delivering 6,500 MW from Bruce Nuclear directly into the Greater Toronto Area at Milton."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-81.5900, 44.3200], [-81.1200, 44.0500], [-80.5500, 43.8500], [-79.9200, 43.5200]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Nanticoke-to-Claireville 500 kV Bulk Loop",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Backbone Line",
            "capacity_mw": 3500,
            "operator": "Hydro One Networks",
            "status": "Operational",
            "description": "Southern Ontario 500 kV backbone linking Lake Erie bulk resources north across the Golden Horseshoe to Claireville Transformer Station."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-80.0800, 42.8000], [-80.0200, 43.2000], [-79.8500, 43.5500], [-79.6200, 43.7600]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Darlington & Pickering to Cherrywood / Claireville 500 kV Ring",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Metropolitan Ring",
            "capacity_mw": 6600,
            "operator": "Hydro One Networks",
            "status": "Operational",
            "description": "Eastern GTA 500 kV bulk ring delivering Darlington and Pickering nuclear generation to Cherrywood and Claireville bulk hubs."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-78.7200, 43.8700], [-79.1300, 43.8600], [-79.3500, 43.8200], [-79.6200, 43.7600]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Ontario-Michigan St. Clair Cross-Border Interties",
            "voltage_kv": 345,
            "volt_class": "345",
            "is_hvdc": False,
            "type": "345 kV / 230 kV AC Interties",
            "capacity_mw": 2200,
            "operator": "Hydro One / DTE Energy",
            "status": "Operational",
            "description": "High-capacity cross-border electrical interties crossing the St. Clair River between Sarnia, Lambton County, Ontario and Marysville, Michigan."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-82.4200, 42.9200], [-82.4600, 42.9000], [-82.4900, 42.8800]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Ontario-New York Niagara Cross-Border Interties",
            "voltage_kv": 345,
            "volt_class": "345",
            "is_hvdc": False,
            "type": "345 kV / 230 kV AC Interties",
            "capacity_mw": 2850,
            "operator": "Hydro One / NYPA",
            "status": "Operational",
            "description": "Major cross-border intertie connecting Sir Adam Beck generating stations in Queenston, Ontario across the Niagara Gorge to NYPA Lewiston / Niagara Switchyard."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-79.0500, 43.1400], [-79.0300, 43.1500], [-79.0000, 43.1500]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Alberta-BC 500 kV Western Intertie (Cranbrook ➔ Langdon)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Cross-Provincial Intertie",
            "capacity_mw": 1200,
            "operator": "AltaLink / BC Hydro",
            "status": "Operational",
            "description": "Primary 500 kV inter-provincial intertie crossing the Crowsnest Pass in the Rocky Mountains connecting BC Hydro and AESO grids."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-115.7500, 49.5200], [-114.8000, 49.6500], [-114.2000, 50.1500], [-113.6700, 50.9800]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "BC Hydro 500 kV Northern Interior Backbone",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Bulk Transmission",
            "capacity_mw": 4500,
            "operator": "BC Hydro",
            "status": "Operational",
            "description": "Long-distance 500 kV backbone delivering Peace River hydro from W.A.C. Bennett Dam south through Williston and Kelly Lake to the Lower Mainland."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-122.2000, 56.0200], [-122.7500, 53.9200], [-121.8000, 51.5000],
                [-120.7800, 50.1100], [-122.7800, 49.2700]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Pacific AC Intertie (PAI 500 kV)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Bulk Corridor",
            "capacity_mw": 4800,
            "operator": "BPA / CAISO",
            "status": "Operational",
            "description": "Double-circuit 500 kV AC intertie linking Columbia River hydro in Oregon to Northern and Central California."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-120.6500, 45.7000], [-121.2000, 43.8000], [-121.4500, 42.0000],
                [-121.8000, 40.5000], [-121.7000, 38.5000]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Pacific DC Intertie (PDCI ±500 kV HVDC)",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": True,
            "type": "±500 kV HVDC Transmission",
            "capacity_mw": 3100,
            "operator": "BPA / LADWP",
            "status": "Operational",
            "description": "846-mile direct current transmission line transmitting 3,100 MW from Celilo Converter Station in Oregon directly to Sylmar in Los Angeles."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-121.1200, 45.6000], [-120.8000, 43.8000], [-119.5000, 41.5000],
                [-117.8000, 38.5000], [-118.4900, 34.3100]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Intermountain Power Project (IPP) ±500 kV HVDC",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": True,
            "type": "±500 kV HVDC Transmission",
            "capacity_mw": 2400,
            "operator": "LADWP / Intermountain Power Agency",
            "status": "Operational",
            "description": "488-mile HVDC transmission corridor transmitting 2,400 MW from Delta, Utah across Nevada to Adelanto Substation in Southern California."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-112.5800, 39.5000], [-114.2000, 38.2000], [-115.8000, 36.5000], [-117.4400, 34.5500]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Maritime Link HVDC",
            "voltage_kv": 200,
            "volt_class": "230",
            "is_hvdc": True,
            "type": "HVDC Submarine Cable",
            "capacity_mw": 500,
            "operator": "Emera Inc.",
            "status": "Operational",
            "description": "170 km subsea/overhead link connecting Bottom Brook, NL across Cabot Strait to Point Aconi, Cape Breton, Nova Scotia."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-58.5500, 48.5500], [-59.2000, 47.6000], [-60.2500, 46.6000], [-60.3200, 46.3200]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "Labrador-Island Link (LIL ±350 kV HVDC)",
            "voltage_kv": 350,
            "volt_class": "345",
            "is_hvdc": True,
            "type": "±350 kV HVDC Subsea & Overhead Line",
            "capacity_mw": 900,
            "operator": "Newfoundland and Labrador Hydro",
            "status": "Operational",
            "description": "1,100 km HVDC transmission link delivering Muskrat Falls hydro from Labrador across the Strait of Belle Isle to Soldiers Pond near St. John's."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-60.4000, 53.2500], [-57.1000, 51.5000], [-56.8000, 50.8000], [-54.5000, 48.5000], [-53.0500, 47.4200]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "PJM 765 kV Bulk Backbone (Rockport ➔ Kammer ➔ Broadford)",
            "voltage_kv": 765,
            "volt_class": "735",
            "is_hvdc": False,
            "type": "765 kV AC Bulk Transmission",
            "capacity_mw": 4500,
            "operator": "American Electric Power (AEP) / PJM",
            "status": "Operational",
            "description": "Premier American 765,000-volt super-grid backbone traversing Indiana, Ohio, West Virginia, and Virginia."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-87.0500, 37.9200], [-85.5000, 38.6000], [-83.2000, 39.1000],
                [-80.8200, 39.8500], [-81.8200, 36.8800]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "NYISO 765 kV Marcy-to-Massena Bulk Corridor",
            "voltage_kv": 765,
            "volt_class": "735",
            "is_hvdc": False,
            "type": "765 kV AC Bulk Transmission",
            "capacity_mw": 4000,
            "operator": "New York Power Authority (NYPA)",
            "status": "Operational",
            "description": "Only 765 kV line in New York State, connecting St. Lawrence hydro and Canadian interties at Massena south through the Adirondacks to Marcy."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-74.8800, 44.9800], [-75.0500, 44.5000], [-75.2500, 43.8000], [-75.2900, 43.1600]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "NYISO Central East 345 kV Marcy South Corridor",
            "voltage_kv": 345,
            "volt_class": "345",
            "is_hvdc": False,
            "type": "345 kV AC Bulk Transmission",
            "capacity_mw": 3200,
            "operator": "NYPA / New York Transco",
            "status": "Operational",
            "description": "Vital Central East transmission corridor unbottling upstate renewable power from Marcy/Edic south to New Scotland and down the Hudson Valley."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-75.2800, 43.1700], [-74.6500, 42.8500], [-73.9100, 42.5900]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "PJM Mid-Atlantic 500 kV Keystone ➔ Juniata ➔ Peach Bottom",
            "voltage_kv": 500,
            "volt_class": "500",
            "is_hvdc": False,
            "type": "500 kV AC Bulk Corridor",
            "capacity_mw": 3500,
            "operator": "PJM Interconnection",
            "status": "Operational",
            "description": "Primary east-west 500 kV energy highway across Pennsylvania supplying Philadelphia, Baltimore, and Washington load centers."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-79.3400, 40.6600], [-77.8000, 40.4000], [-76.8000, 40.1000], [-76.2700, 39.7600]
            ]
        }
    },
    {
        "type": "Feature",
        "properties": {
            "name": "ERCOT 345 kV CREZ Western Wind/Solar Loop",
            "voltage_kv": 345,
            "volt_class": "345",
            "is_hvdc": False,
            "type": "345 kV AC Renewable Energy Zone Backbone",
            "capacity_mw": 4500,
            "operator": "Oncor / LCRA / ERCOT",
            "status": "Operational",
            "description": "Competitive Renewable Energy Zone backbone transmitting massive West Texas wind and solar generation eastward into DFW and Austin/San Antonio."
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [-102.5000, 32.1000], [-100.2000, 31.8000], [-98.5000, 32.2000], [-97.1000, 32.7000]
            ]
        }
    }
]

# 2. Bulk Substations & Converter Stations (45+ major nodes)
SUBSTATIONS = [
    # Canada - Quebec
    {"name": "Radisson 735 kV Substation", "lat": 53.7900, "lng": -77.7400, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV Bulk Collector & Switching Hub", "circuits": 6},
    {"name": "Nemiscau 735 kV Substation", "lat": 51.9000, "lng": -76.9000, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV Bulk Switching Station", "circuits": 4},
    {"name": "Chibougamau 735 kV Substation", "lat": 49.9100, "lng": -74.3800, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV Northern Grid Hub", "circuits": 4},
    {"name": "Jacques-Cartier 735 kV Substation", "lat": 46.8800, "lng": -71.5200, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV Metropolitan Receiving Hub", "circuits": 5},
    {"name": "Lévis 735/315 kV Substation", "lat": 46.7500, "lng": -71.1800, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735/315 kV Regional Terminal", "circuits": 6},
    {"name": "Boucherville 735 kV Substation", "lat": 45.5800, "lng": -73.4500, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV Montreal South Shore Ring Hub", "circuits": 8},
    {"name": "Bout-de-l’Île 735/315 kV Substation", "lat": 45.6900, "lng": -73.5000, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735/315 kV East Montreal Receiving Hub", "circuits": 7},
    {"name": "Hertel 735/315 kV Converter Terminal", "lat": 45.3800, "lng": -73.4900, "kv": 735, "volt_class": "735", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "735 kV CHPE HVDC Link Terminal", "circuits": 5},
    {"name": "Beauharnois 230/120 kV Switchyard", "lat": 45.3100, "lng": -73.8800, "kv": 230, "volt_class": "230", "operator": "Hydro-Québec TransÉnergie", "state": "QC", "country": "Canada", "type": "230 kV Hydro Generation & Industrial Hub", "circuits": 6},

    # Canada - Ontario
    {"name": "Bruce Nuclear 500 kV Switching Station", "lat": 44.3200, "lng": -81.5900, "kv": 500, "volt_class": "500", "operator": "Hydro One Networks", "state": "ON", "country": "Canada", "type": "500 kV Nuclear Generation Outlet (6,500 MW)", "circuits": 8},
    {"name": "Milton 500 kV Switching Station", "lat": 43.5200, "lng": -79.9200, "kv": 500, "volt_class": "500", "operator": "Hydro One Networks", "state": "ON", "country": "Canada", "type": "500 kV GTA West Transmission Nexus", "circuits": 8},
    {"name": "Claireville 500/230 kV Transformer Station", "lat": 43.7600, "lng": -79.6200, "kv": 500, "volt_class": "500", "operator": "Hydro One Networks", "state": "ON", "country": "Canada", "type": "500/230 kV Greater Toronto Backbone Hub", "circuits": 10},
    {"name": "Cherrywood 500/230 kV Transformer Station", "lat": 43.8600, "lng": -79.1300, "kv": 500, "volt_class": "500", "operator": "Hydro One Networks", "state": "ON", "country": "Canada", "type": "500/230 kV Eastern GTA Nuclear Hub", "circuits": 8},
    {"name": "Lambton 345/230 kV Switching Station", "lat": 42.9200, "lng": -82.4200, "kv": 345, "volt_class": "345", "operator": "Hydro One Networks", "state": "ON", "country": "Canada", "type": "345/230 kV Michigan Intertie Terminal", "circuits": 6},
    {"name": "Sir Adam Beck 345/230 kV Switchyard", "lat": 43.1400, "lng": -79.0500, "kv": 345, "volt_class": "345", "operator": "Hydro One / NYPA", "state": "ON", "country": "Canada", "type": "345 kV Niagara Hydro Generation & NY Intertie", "circuits": 8},

    # Canada - Western Provinces
    {"name": "Dorsey 500 kV / HVDC Converter Station", "lat": 49.9800, "lng": -97.4200, "kv": 500, "volt_class": "500", "operator": "Manitoba Hydro", "state": "MB", "country": "Canada", "type": "500 kV HVDC Inverter & US Intertie Terminal", "circuits": 7},
    {"name": "Henday 500 kV Converter Station", "lat": 56.5200, "lng": -94.2000, "kv": 500, "volt_class": "500", "operator": "Manitoba Hydro", "state": "MB", "country": "Canada", "type": "500 kV Nelson River Bipole II Terminal", "circuits": 4},
    {"name": "Keewatinoow 500 kV Converter Station", "lat": 56.7000, "lng": -93.8500, "kv": 500, "volt_class": "500", "operator": "Manitoba Hydro", "state": "MB", "country": "Canada", "type": "500 kV Nelson River Bipole III Terminal", "circuits": 4},
    {"name": "Genesee 500/240 kV Substation", "lat": 53.3400, "lng": -114.3000, "kv": 500, "volt_class": "500", "operator": "AltaLink / Capital Power", "state": "AB", "country": "Canada", "type": "500 kV Central Alberta Generation Hub", "circuits": 6},
    {"name": "Sundance / Keephills 240 kV Switching Hub", "lat": 53.5100, "lng": -114.5500, "kv": 240, "volt_class": "230", "operator": "AltaLink / TransAlta", "state": "AB", "country": "Canada", "type": "240 kV Thermal & Peaking Hub", "circuits": 5},
    {"name": "Langdon 500/240 kV Substation", "lat": 50.9800, "lng": -113.6700, "kv": 500, "volt_class": "500", "operator": "AltaLink", "state": "AB", "country": "Canada", "type": "500/240 kV Calgary East Hub & BC Intertie Node", "circuits": 6},
    {"name": "Nicola 500 kV Substation", "lat": 50.1100, "lng": -120.7800, "kv": 500, "volt_class": "500", "operator": "BC Hydro", "state": "BC", "country": "Canada", "type": "500 kV Southern BC Transmission Nexus", "circuits": 6},
    {"name": "Williston 500 kV Substation", "lat": 53.9200, "lng": -122.7500, "kv": 500, "volt_class": "500", "operator": "BC Hydro", "state": "BC", "country": "Canada", "type": "500 kV Peace River Hydro Receiving Hub", "circuits": 5},
    {"name": "Meridian 500/230 kV Substation", "lat": 49.2700, "lng": -122.7800, "kv": 500, "volt_class": "500", "operator": "BC Hydro", "state": "BC", "country": "Canada", "type": "500/230 kV Vancouver Lower Mainland Terminal", "circuits": 8},

    # Canada - Atlantic
    {"name": "Soldiers Pond Converter Station", "lat": 47.4200, "lng": -53.0500, "kv": 350, "volt_class": "345", "operator": "Newfoundland & Labrador Hydro", "state": "NL", "country": "Canada", "type": "350 kV LIL HVDC Southern Inverter Terminal", "circuits": 4},
    {"name": "Point Aconi Converter Station", "lat": 46.3200, "lng": -60.3200, "kv": 200, "volt_class": "230", "operator": "Emera Inc.", "state": "NS", "country": "Canada", "type": "200 kV Maritime Link Converter Terminal", "circuits": 4},
    {"name": "Salisbury 345/138 kV Substation", "lat": 46.0300, "lng": -65.0500, "kv": 345, "volt_class": "345", "operator": "NB Power", "state": "NB", "country": "Canada", "type": "345 kV Central New Brunswick Bulk Node", "circuits": 5},

    # United States - NYISO / ISO-NE
    {"name": "Marcy 765/345 kV Substation", "lat": 43.1600, "lng": -75.2900, "kv": 765, "volt_class": "735", "operator": "New York Power Authority (NYPA)", "state": "NY", "country": "US", "type": "765/345 kV NYISO Backbone Nexus", "circuits": 8},
    {"name": "Massena 765/230 kV Substation", "lat": 44.9800, "lng": -74.8800, "kv": 765, "volt_class": "735", "operator": "NYPA", "state": "NY", "country": "US", "type": "765 kV St. Lawrence / Canadian Intertie Hub", "circuits": 5},
    {"name": "Edic 345 kV Switching Station", "lat": 43.1700, "lng": -75.2800, "kv": 345, "volt_class": "345", "operator": "National Grid / NYISO", "state": "NY", "country": "US", "type": "345 kV Central East Corridor Hub", "circuits": 6},
    {"name": "New Scotland 345 kV Substation", "lat": 42.5900, "lng": -73.9100, "kv": 345, "volt_class": "345", "operator": "National Grid / NYPA", "state": "NY", "country": "US", "type": "345 kV Capital District Bulk Terminal", "circuits": 6},
    {"name": "Astoria East / West 345 kV Complex", "lat": 40.7700, "lng": -73.9100, "kv": 345, "volt_class": "345", "operator": "ConEdison / NYPA", "state": "NY", "country": "US", "type": "345 kV NYC Power Gateway & CHPE Terminal", "circuits": 10},
    {"name": "Ramapo 500/345 kV Substation", "lat": 41.1300, "lng": -74.1500, "kv": 500, "volt_class": "500", "operator": "Orange & Rockland / ConEd", "state": "NY", "country": "US", "type": "500/345 kV PJM / NYISO Interconnection Hub", "circuits": 6},
    {"name": "Sandy Pond 450 kV HVDC Converter Station", "lat": 42.5500, "lng": -71.5600, "kv": 450, "volt_class": "500", "operator": "National Grid / ISO-NE", "state": "MA", "country": "US", "type": "450 kV Phase II HVDC Terminal (Hydro-Québec)", "circuits": 4},

    # United States - PJM / MISO / WECC / ERCOT
    {"name": "Rockport 765 kV Switching Station", "lat": 37.9200, "lng": -87.0500, "kv": 765, "volt_class": "735", "operator": "American Electric Power / PJM", "state": "IN", "country": "US", "type": "765 kV Super-Grid Generation Nexus", "circuits": 6},
    {"name": "Kammer 765/500 kV Substation", "lat": 39.8500, "lng": -80.8200, "kv": 765, "volt_class": "735", "operator": "AEP / PJM", "state": "WV", "country": "US", "type": "765/500 kV Ohio River Bulk Terminal", "circuits": 6},
    {"name": "Broadford 765 kV Substation", "lat": 36.8800, "lng": -81.8200, "kv": 765, "volt_class": "735", "operator": "AEP / PJM", "state": "VA", "country": "US", "type": "765 kV Appalachian Transmission Hub", "circuits": 5},
    {"name": "Peach Bottom 500 kV Switchyard", "lat": 39.7600, "lng": -76.2700, "kv": 500, "volt_class": "500", "operator": "PECO / PJM", "state": "PA", "country": "US", "type": "500 kV Nuclear Outlet (2,770 MW)", "circuits": 6},
    {"name": "Blackberry 500/230 kV Substation", "lat": 47.2300, "lng": -93.5200, "kv": 500, "volt_class": "500", "operator": "Minnesota Power", "state": "MN", "country": "US", "type": "500 kV Great Northern Line US Terminal", "circuits": 5},
    {"name": "Celilo HVDC Converter Station", "lat": 45.6000, "lng": -121.1200, "kv": 500, "volt_class": "500", "operator": "Bonneville Power Administration", "state": "OR", "country": "US", "type": "500 kV Pacific DC Intertie Northern Terminal", "circuits": 4},
    {"name": "Sylmar HVDC Converter Station", "lat": 34.3100, "lng": -118.4900, "kv": 500, "volt_class": "500", "operator": "LADWP", "state": "CA", "country": "US", "type": "500 kV Pacific DC Intertie Southern Terminal", "circuits": 4},
    {"name": "Delta IPP HVDC Converter Station", "lat": 39.5000, "lng": -112.5800, "kv": 500, "volt_class": "500", "operator": "Intermountain Power Agency", "state": "UT", "country": "US", "type": "500 kV IPP Western HVDC Terminal", "circuits": 4},
    {"name": "Adelanto HVDC Converter Station", "lat": 34.5500, "lng": -117.4400, "kv": 500, "volt_class": "500", "operator": "LADWP", "state": "CA", "country": "US", "type": "500 kV IPP Southern Converter Terminal", "circuits": 4}
]

# 3. Hyperscale Datacenters & AI Computing Load Hubs (30+ major facilities)
DATACENTERS = [
    # Montreal Clean Hydro AI Cluster
    {"name": "AWS Canada Central (Montreal Region - YUL50)", "operator": "Amazon Web Services (AWS)", "mw": 250, "lat": 45.4700, "lng": -73.7200, "state": "QC", "country": "Canada", "metro": "Montreal Metro", "status": "Operational"},
    {"name": "Google Cloud (Montreal northamerica-northeast1)", "operator": "Google Cloud Platform", "mw": 180, "lat": 45.5200, "lng": -73.6500, "state": "QC", "country": "Canada", "metro": "Montreal Metro", "status": "Operational"},
    {"name": "Microsoft Azure Canada Central (Montreal Campus)", "operator": "Microsoft Azure", "mw": 200, "lat": 45.5000, "lng": -73.6800, "state": "QC", "country": "Canada", "metro": "Montreal Metro", "status": "Operational"},
    {"name": "OVHcloud Beauharnois Hyperscale (Clean Hydro)", "operator": "OVHcloud", "mw": 120, "lat": 45.3100, "lng": -73.8800, "state": "QC", "country": "Canada", "metro": "Beauharnois / Montreal", "status": "Operational"},
    {"name": "Vantage Data Centers QC1 Campus", "operator": "Vantage Data Centers", "mw": 110, "lat": 45.4500, "lng": -73.8100, "state": "QC", "country": "Canada", "metro": "Pointe-Claire, QC", "status": "Operational"},
    {"name": "QScale Q01 AI Computing Campus", "operator": "QScale", "mw": 140, "lat": 46.7800, "lng": -71.1800, "state": "QC", "country": "Canada", "metro": "Lévis / Quebec City", "status": "Operational"},
    {"name": "Cologix MTL7 / MTL8 Hyperscale Hub", "operator": "Cologix", "mw": 90, "lat": 45.4900, "lng": -73.5600, "state": "QC", "country": "Canada", "metro": "Downtown Montreal", "status": "Operational"},

    # Toronto / GTA Cloud Corridor
    {"name": "Microsoft Azure Canada Central (Toronto Campus)", "operator": "Microsoft Azure", "mw": 220, "lat": 43.6500, "lng": -79.3800, "state": "ON", "country": "Canada", "metro": "Toronto Metro", "status": "Operational"},
    {"name": "AWS Canada Central (Toronto Compute Cluster)", "operator": "Amazon Web Services", "mw": 180, "lat": 43.7200, "lng": -79.5200, "state": "ON", "country": "Canada", "metro": "Toronto Metro", "status": "Operational"},
    {"name": "Equinix TR2 / TR3 IBX Data Center", "operator": "Equinix", "mw": 85, "lat": 43.6500, "lng": -79.3600, "state": "ON", "country": "Canada", "metro": "Downtown Toronto", "status": "Operational"},
    {"name": "Cologix TOR3 Downtown Interconnection Hub", "operator": "Cologix", "mw": 75, "lat": 43.6500, "lng": -79.3900, "state": "ON", "country": "Canada", "metro": "Downtown Toronto", "status": "Operational"},
    {"name": "Digital Realty TOR1 / TOR2 Campus", "operator": "Digital Realty", "mw": 95, "lat": 43.8100, "lng": -79.5500, "state": "ON", "country": "Canada", "metro": "Vaughan / GTA North", "status": "Operational"},
    {"name": "Vantage Data Centers ON1 Campus", "operator": "Vantage Data Centers", "mw": 100, "lat": 43.7500, "lng": -79.4800, "state": "ON", "country": "Canada", "metro": "Toronto Metro", "status": "Operational"},

    # Western Canada Hubs
    {"name": "AWS Canada West (Calgary Region - YBW50)", "operator": "Amazon Web Services", "mw": 200, "lat": 51.0500, "lng": -114.0500, "state": "AB", "country": "Canada", "metro": "Calgary Metro", "status": "Operational"},
    {"name": "eStruxture CAL-2 Hyperscale Campus", "operator": "eStruxture Data Centers", "mw": 90, "lat": 51.0800, "lng": -113.9800, "state": "AB", "country": "Canada", "metro": "Calgary East", "status": "Operational"},
    {"name": "Cologix VAN1 / VAN2 Gateway", "operator": "Cologix", "mw": 45, "lat": 49.2800, "lng": -123.1200, "state": "BC", "country": "Canada", "metro": "Vancouver Metro", "status": "Operational"},

    # US Mega Hyperscale & AI Hubs
    {"name": "AWS US-East Data Center Alley (Ashburn)", "operator": "Amazon Web Services (AWS)", "mw": 1800, "lat": 39.0400, "lng": -77.4900, "state": "VA", "country": "US", "metro": "Northern Virginia", "status": "Operational"},
    {"name": "Microsoft Azure US-East (Sterling Campus)", "operator": "Microsoft Azure", "mw": 1200, "lat": 39.0100, "lng": -77.4300, "state": "VA", "country": "US", "metro": "Northern Virginia", "status": "Operational"},
    {"name": "Google Cloud US-East (Loudoun County)", "operator": "Google Cloud Platform", "mw": 900, "lat": 39.0600, "lng": -77.5100, "state": "VA", "country": "US", "metro": "Northern Virginia", "status": "Operational"},
    {"name": "Meta Hyperscale AI Center (New Albany)", "operator": "Meta Platforms", "mw": 600, "lat": 40.0800, "lng": -82.7800, "state": "OH", "country": "US", "metro": "Columbus, OH", "status": "Operational"},
    {"name": "AWS US-East-2 (Columbus AI Cluster)", "operator": "Amazon Web Services", "mw": 750, "lat": 40.0200, "lng": -82.9500, "state": "OH", "country": "US", "metro": "Columbus, OH", "status": "Operational"},
    {"name": "Google Cloud Central (Council Bluffs Campus)", "operator": "Google Cloud Platform", "mw": 800, "lat": 41.2200, "lng": -95.8500, "state": "IA", "country": "US", "metro": "Omaha / Council Bluffs", "status": "Operational"},
    {"name": "Microsoft Azure AI Mega-Campus (Des Moines)", "operator": "Microsoft Azure", "mw": 650, "lat": 41.5800, "lng": -93.6200, "state": "IA", "country": "US", "metro": "Des Moines, IA", "status": "Operational"},
    {"name": "Vantage Data Centers Silicon Valley (Santa Clara)", "operator": "Vantage Data Centers", "mw": 300, "lat": 37.3800, "lng": -121.9600, "state": "CA", "country": "US", "metro": "Silicon Valley", "status": "Operational"},
    {"name": "Meta Prineville Hyperscale Data Center", "operator": "Meta Platforms", "mw": 450, "lat": 44.3000, "lng": -120.8400, "state": "OR", "country": "US", "metro": "Central Oregon", "status": "Operational"},
    {"name": "Apple Maiden Compute Center", "operator": "Apple Inc.", "mw": 350, "lat": 35.5800, "lng": -81.2100, "state": "NC", "country": "US", "metro": "Charlotte Metro, NC", "status": "Operational"},
    {"name": "Microsoft Azure Phoenix (Goodyear Hub)", "operator": "Microsoft Azure", "mw": 500, "lat": 33.5800, "lng": -112.3500, "state": "AZ", "country": "US", "metro": "Phoenix Metro", "status": "Operational"},
    {"name": "AWS US-West-2 (Quincy Columbia Hydro Hub)", "operator": "Amazon Web Services", "mw": 700, "lat": 47.2300, "lng": -119.8500, "state": "WA", "country": "US", "metro": "Central Washington", "status": "Operational"},
    {"name": "CyrusOne DFW Hyperscale Center", "operator": "CyrusOne", "mw": 250, "lat": 32.9700, "lng": -96.8900, "state": "TX", "country": "US", "metro": "Dallas-Fort Worth", "status": "Operational"},
    {"name": "Digital Realty Chicago Metro (Franklin Park)", "operator": "Digital Realty", "mw": 400, "lat": 41.9800, "lng": -87.9300, "state": "IL", "country": "US", "metro": "Chicago Metro", "status": "Operational"}
]


def generate_enrichment_cache():
    print("[CACHE] Querying HIFLD ArcGIS Transmission Grid...")
    hifld_lines = []

    # 1. 765kV Lines
    try:
        url_700 = "https://services1.arcgis.com/Hp6G80Pky0om7QvQ/arcgis/rest/services/Electric_Power_Transmission_Lines/FeatureServer/0/query?where=VOLTAGE%20%3E%3D%20700&outFields=ID,TYPE,STATUS,OWNER,VOLTAGE,VOLT_CLASS,SUB_1,SUB_2&f=geojson&resultRecordCount=100"
        req = urllib.request.Request(url_700, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            for f in d.get("features", []):
                p = f.get("properties", {})
                v = int(p.get("VOLTAGE") or 765)
                sub1 = p.get("SUB_1") or "Substation A"
                sub2 = p.get("SUB_2") or "Substation B"
                owner = p.get("OWNER") or "AEP / PJM"
                f["properties"] = {
                    "name": f"{owner}: {sub1} ➔ {sub2} ({v} kV)",
                    "voltage_kv": v,
                    "volt_class": "735",
                    "is_hvdc": False,
                    "type": f"{v} kV AC Bulk Transmission",
                    "capacity_mw": 3500,
                    "operator": owner,
                    "status": "Operational",
                    "description": f"Bulk {v} kV transmission line connecting {sub1} and {sub2}."
                }
                hifld_lines.append(f)
        print(f"  • Retrieved {len(hifld_lines)} 765kV features.")
    except Exception as e:
        print(f"  [WARN] Failed to retrieve HIFLD 765kV lines: {e}")

    # 2. 500kV Lines
    try:
        url_500 = "https://services1.arcgis.com/Hp6G80Pky0om7QvQ/arcgis/rest/services/Electric_Power_Transmission_Lines/FeatureServer/0/query?where=VOLTAGE%20%3D%20500&outFields=ID,TYPE,STATUS,OWNER,VOLTAGE,VOLT_CLASS,SUB_1,SUB_2&f=geojson&resultRecordCount=120"
        req = urllib.request.Request(url_500, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            d = json.loads(resp.read().decode("utf-8"))
            cnt = 0
            for f in d.get("features", []):
                p = f.get("properties", {})
                v = int(p.get("VOLTAGE") or 500)
                sub1 = p.get("SUB_1") or "Substation A"
                sub2 = p.get("SUB_2") or "Substation B"
                owner = p.get("OWNER") or "Regional Grid Operator"
                f["properties"] = {
                    "name": f"{owner}: {sub1} ➔ {sub2} (500 kV)",
                    "voltage_kv": 500,
                    "volt_class": "500",
                    "is_hvdc": False,
                    "type": "500 kV AC Backbone Line",
                    "capacity_mw": 2200,
                    "operator": owner,
                    "status": "Operational",
                    "description": f"500 kV bulk transmission line between {sub1} and {sub2}."
                }
                hifld_lines.append(f)
                cnt += 1
        print(f"  • Retrieved {cnt} 500kV features.")
    except Exception as e:
        print(f"  [WARN] Failed to retrieve HIFLD 500kV lines: {e}")

    all_lines = list(CURATED_LINES) + hifld_lines

    substations_features = []
    for sub in SUBSTATIONS:
        substations_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [sub["lng"], sub["lat"]]},
            "properties": {
                "name": sub["name"],
                "voltage_kv": sub["kv"],
                "volt_class": sub["volt_class"],
                "operator": sub["operator"],
                "type": sub["type"],
                "circuits": sub["circuits"],
                "state": sub["state"],
                "country": sub["country"],
                "status": "Operational"
            }
        })

    datacenters_features = []
    for dc in DATACENTERS:
        datacenters_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [dc["lng"], dc["lat"]]},
            "properties": {
                "name": dc["name"],
                "operator": dc["operator"],
                "capacity_mw": dc["mw"],
                "metro": dc["metro"],
                "state": dc["state"],
                "country": dc["country"],
                "status": dc["status"],
                "type": "Hyperscale Cloud & AI Load Center"
            }
        })

    payload = {
        "transmission_lines": all_lines,
        "substations": substations_features,
        "datacenters": datacenters_features
    }

    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f)

    print(f"[CACHE OK] Saved {CACHE_FILE} ({CACHE_FILE.stat().st_size / 1024:.2f} KB).")
    return payload


if __name__ == "__main__":
    generate_enrichment_cache()
