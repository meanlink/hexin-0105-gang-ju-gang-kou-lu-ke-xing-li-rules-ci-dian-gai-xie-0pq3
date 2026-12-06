"""Quantize passenger measurements conservatively without inferring an unknown unit."""
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import re

WEIGHT = {
    ("kg",):"kg",("g",):"g",("lb",):"lb",("lbs",):"lb",("pounds",):"lb",
    ("千","克"):"kg",("公","斤"):"kg",("克",):"g",("磅",):"lb",("斤",):"jin",
}
LENGTH = {
    ("cm",):"cm",("mm",):"mm",("m",):"m",("in",):"in",("inch",):"in",("inches",):"in",
    ("厘","米"):"cm",("毫","米"):"mm",("英","寸"):"in",("米",):"m",
}
QUANTITY = {("pieces",):"pieces",("piece",):"pieces",("件",):"pieces"}
SEPARATORS = {"×","x","by"}
PROFILES = {"metric-catty":"500","regional-catty":"600"}
GRAMS = {"kg":Decimal(1000),"g":Decimal(1),"lb":Decimal("453.59237")}
MM = {"cm":Decimal(10),"mm":Decimal(1),"m":Decimal(1000),"in":Decimal("25.4")}
NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")


def can_read(word):
    return bool(word and NUMBER.fullmatch(word))


def unit_at(tokens,start,catalogue):
    for width in (2,1):
        piece = tokens[start:start+width]
        if len(piece)==width and piece in catalogue:
            return catalogue[piece],start+width
    return None,start


def value(token):
    try:
        result = Decimal(token)
    except InvalidOperation:
        return None
    if not result.is_finite() or not 0<result<=1000000 or len(token.replace(".",""))>10:
        return None
    return result


def ceiling(estimate, scale):
    return int((estimate*scale).to_integral_value(rounding=ROUND_CEILING))


def size_grammar(tokens,index):
    consumed = index
    axes = []
    connects = False
    while consumed<len(tokens) and can_read(tokens[consumed]):
        amount = value(tokens[consumed])
        unit,end = unit_at(tokens,consumed+1,LENGTH)
        axes.append((amount,unit))
        consumed = end
        connects = consumed<len(tokens) and tokens[consumed] in SEPARATORS
        if not connects:
            break
        consumed += 1
    return axes,consumed,connects


def dimensions(axes):
    if len(axes)!=3:
        return None,"dimension_axis_count"
    units = [unit for _,unit in axes]
    if units[0] is units[1] is None and units[2]:
        units = [units[2]]*3
    if any(unit is None for unit in units):
        return None,"dimension_unit_required"
    if any(amount is None for amount,_ in axes):
        return None,"dimension_value_invalid"
    weights = [ceiling(amount,MM[unit]) for (amount,_),unit in zip(axes,units)]
    if max(weights)>20000:
        return None,"dimension_value_invalid"
    return sorted(weights,reverse=True),None


def mass(amount,unit,profile):
    if amount is None:
        return None,"weight_value_invalid"
    if unit=="jin" and profile not in PROFILES:
        return None,"catty_definition_required"
    scale = Decimal(PROFILES[profile]) if unit=="jin" else GRAMS[unit]
    grams = ceiling(amount,scale)
    return (grams,None) if grams<=100000 else (None,"weight_value_invalid")


def collect(query, tokens, occupied, profile):
    terms = tuple("" if i in occupied else word for i,word in enumerate(tokens))
    collected = {"weight_g":[],"dimension_mm":[],"pieces":[]}
    weight_per_piece = False
    issues = []
    if re.search(r"(?<=\d),(?=\d)",query):
        issues.append("decimal_separator_ambiguous")
    if re.search(r"(?<![\d.])\.\d",query):
        issues.append("leading_decimal_zero_required")
    i = 0
    while i<len(terms):
        if not can_read(terms[i]):
            i += 1
            continue
        negative = i>0 and terms[i-1] in ("-","−","+","/")
        axes,end,trailing = size_grammar(terms,i)
        if len(axes)>1 or end>i+1:
            item,issue = (None,"dimension_axis_count") if trailing else dimensions(axes)
            key = "dimension_mm"
        else:
            amount = value(terms[i])
            unit,end = unit_at(terms,i+1,WEIGHT)
            if unit:
                item,issue = mass(amount,unit,profile)
                key = "weight_g"
            else:
                unit,end = unit_at(terms,i+1,QUANTITY)
                if not unit:
                    issues.append("quantity_unit_required")
                    i += 1
                    continue
                item = int(amount) if amount and amount==int(amount) and amount<=12 else None
                issue = None if item else "piece_count_invalid"
                key = "pieces"
        if negative:
            issues.append("signed_quantity_invalid")
        elif issue:
            issues.append(issue)
        else:
            collected[key].append(item)
            if key=="weight_g":
                after = terms[end:end+2]
                before = terms[max(0,i-2):i]
                weight_per_piece |= bool(after[:1]==("each",) or after==("per","piece") or before==("每","件"))
        i = end
    if any(count>1 for count in collected["pieces"]) and collected["weight_g"] and not weight_per_piece:
        issues.append("per_piece_weight_required")
    for category, found in collected.items():
        if found and any(value!=found[0] for value in found):
            issues.append(f"{category}_conflict")
    return {
        "weight_g":collected["weight_g"][0] if collected["weight_g"] else None,
        "dimension_mm":collected["dimension_mm"][0] if collected["dimension_mm"] else None,
        "pieces":collected["pieces"][0] if collected["pieces"] else 1,
        "issues":sorted(set(issues)),
    }
