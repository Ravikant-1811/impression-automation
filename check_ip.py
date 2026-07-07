"""Print the IP and country Google actually sees, via the attached Chrome."""
import sys
sys.path.insert(0, "src")
import engines

d = engines.make_driver()
try:
    d.get("https://ipinfo.io/json")
    import json, re
    txt = d.find_element("tag name", "body").text
    info = json.loads(re.search(r"\{.*\}", txt, re.S).group())
    print(f"ip      : {info.get('ip')}")
    print(f"country : {info.get('country')}   city: {info.get('city')}")
    print(f"org     : {info.get('org','')[:60]}")
    print("\nUS results need country == US")
finally:
    engines.close_driver(d)
