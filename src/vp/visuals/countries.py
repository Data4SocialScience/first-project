"""How the people of a country are called in English.

The picture model makes "South Asian" people all alike, and the owner did not take them for people of
the viewers' own country (2 January 2027). So an order may name that one country; every other name
in an order stays refused. See `vp.visuals.made.allowed`.
"""

from __future__ import annotations

import re

_LIST = """
Afghanistan Afghan; Albania Albanian; Algeria Algerian; Angola Angolan; Argentina Argentine;
Armenia Armenian; Australia Australian; Austria Austrian; Azerbaijan Azerbaijani; Bahrain Bahraini;
Bangladesh Bangladeshi; Belarus Belarusian; Belgium Belgian; Benin Beninese; Bhutan Bhutanese;
Bolivia Bolivian; Bosnia Bosnian; Botswana Botswanan; Brazil Brazilian; Britain British;
Bulgaria Bulgarian; Burundi Burundian; Cambodia Cambodian; Cameroon Cameroonian; Canada Canadian;
Chad Chadian; Chile Chilean; China Chinese; Colombia Colombian; Costa_Rica Costa_Rican;
Croatia Croatian; Cuba Cuban; Cyprus Cypriot; Czechia Czech; Denmark Danish; Ecuador Ecuadorian;
Egypt Egyptian; El_Salvador Salvadoran; England English; Eritrea Eritrean; Estonia Estonian;
Ethiopia Ethiopian; Fiji Fijian; Finland Finnish; France French; Gabon Gabonese; Gambia Gambian;
Georgia Georgian; Germany German; Ghana Ghanaian; Greece Greek; Guatemala Guatemalan;
Guinea Guinean; Haiti Haitian; Honduras Honduran; Hungary Hungarian; Iceland Icelandic;
India Indian; Indonesia Indonesian; Iran Iranian; Iraq Iraqi; Ireland Irish; Israel Israeli;
Italy Italian; Ivory_Coast Ivorian; Jamaica Jamaican; Japan Japanese; Jordan Jordanian;
Kazakhstan Kazakh; Kenya Kenyan; Kosovo Kosovar; Kuwait Kuwaiti; Kyrgyzstan Kyrgyz; Laos Laotian;
Latvia Latvian; Lebanon Lebanese; Liberia Liberian; Libya Libyan; Lithuania Lithuanian;
Madagascar Malagasy; Malawi Malawian; Malaysia Malaysian; Maldives Maldivian; Mali Malian;
Malta Maltese; Mauritania Mauritanian; Mauritius Mauritian; Mexico Mexican; Moldova Moldovan;
Mongolia Mongolian; Montenegro Montenegrin; Morocco Moroccan; Mozambique Mozambican;
Myanmar Burmese; Namibia Namibian; Nepal Nepali; Netherlands Dutch; New_Zealand New_Zealander;
Nicaragua Nicaraguan; Nigeria Nigerian; North_Macedonia Macedonian; Norway Norwegian; Oman Omani;
Pakistan Pakistani; Palestine Palestinian; Panama Panamanian; Paraguay Paraguayan; Peru Peruvian;
Philippines Filipino; Poland Polish; Portugal Portuguese; Qatar Qatari; Romania Romanian;
Russia Russian; Rwanda Rwandan; Saudi_Arabia Saudi; Scotland Scottish; Senegal Senegalese;
Serbia Serbian; Sierra_Leone Sierra_Leonean; Singapore Singaporean; Slovakia Slovak;
Slovenia Slovenian; Somalia Somali; South_Africa South_African; South_Korea Korean; Spain Spanish;
Sri_Lanka Sri_Lankan; Sudan Sudanese; Sweden Swedish; Switzerland Swiss; Syria Syrian;
Taiwan Taiwanese; Tajikistan Tajik; Tanzania Tanzanian; Thailand Thai; Togo Togolese;
Tunisia Tunisian; Turkey Turkish; Turkiye Turkish; Turkmenistan Turkmen; UAE Emirati;
Uganda Ugandan; UK British; Ukraine Ukrainian; United_Arab_Emirates Emirati;
United_Kingdom British; United_States American; Uruguay Uruguayan; USA American; US American;
Uzbekistan Uzbek; Venezuela Venezuelan; Vietnam Vietnamese; Wales Welsh; Yemen Yemeni;
Zambia Zambian; Zimbabwe Zimbabwean
"""
_PEOPLE_OF = {
    country.replace("_", " "): people.replace("_", " ")
    for country, people in (pair.split() for pair in _LIST.replace("\n", " ").split(";"))
}
# The longest name first: "South Sudan" and "Guinea-Bissau" are not in the list, and "Nigeria"
# is not "Niger".
_NAMED = re.compile(
    "|".join(
        rf"(?<![\w-]){re.escape(name)}(?![\w-])"
        for name in sorted({*_PEOPLE_OF, *_PEOPLE_OF.values()}, key=len, reverse=True)
    )
)
_NEIGHBOURS = re.compile(r"\b(?:South Sudan|Equatorial Guinea|Papua New Guinea|North Korea)\b")


def people_of(audience: str) -> str:
    """ "Pakistani" for an audience in Pakistan. Nothing when it names no country, or several."""
    if _NEIGHBOURS.search(audience):
        return ""
    found = {_PEOPLE_OF.get(name, name) for name in _NAMED.findall(audience)}
    return found.pop() if len(found) == 1 else ""


def own_names(people: str) -> frozenset[str]:
    """The words that may stand in an order for these people: their name and their country's."""
    names = {people, *countries_of(people)}
    return frozenset(word for name in names if people for word in name.split())


def countries_of(people: str) -> tuple[str, ...]:
    """Every name of the country of these people: UK, Britain, United Kingdom for British."""
    return tuple(country for country, name in _PEOPLE_OF.items() if name == people)
