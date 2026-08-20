import re
from datetime import datetime
import pytz

def get_template_variables(content: str) -> list[str]:
    """Extract placeholder variable names (e.g., {VARIABLE}) from template content."""
    # Find all variables matching {VAR_NAME} but exclude duplicates and preserve order
    found = re.findall(r'\{([A-Za-z0-9_]+)\}', content)
    seen = set()
    return [x for x in found if not (x in seen or seen.add(x))]

def format_caption(template_content: str, variables: dict) -> str:
    """Format template with user provided inputs and automated variables like {DATE}."""
    tz = pytz.timezone('Asia/Tashkent')
    current_date = datetime.now(tz).strftime('%d.%m.%Y')
    
    # Pre-populate automatic variables if not manually provided
    full_vars = {
        'DATE': current_date,
        **variables
    }
    
    # We want to format only the variables that exist in the dictionary.
    # To prevent KeyError, we can use a custom format mapping.
    class SafeDict(dict):
        def __missing__(self, key):
            return '{' + key + '}'
            
    return template_content.format_map(SafeDict(full_vars))
