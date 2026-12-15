/**
 * Starter catalog: common items a Nepali kirana / grocery shop sells, so an
 * owner can add them with a tap instead of typing every detail.
 *
 * Prices are SUGGESTIONS (typical Kathmandu retail / MRP at the time of
 * writing). They differ by place and change over time, so the add screen
 * always lets the owner change them, and cost is estimated from a usual
 * shop margin for the category unless an item states its own.
 */

import type { Unit } from "@/types/api";

export interface CatalogCategory {
  key: string;
  en: string;
  ne: string;
  /** Usual retail margin, used to estimate the cost price. */
  margin: number;
  /** Alert when stock falls to this (in the item's unit). */
  lowStock: number;
}

export interface CatalogItem {
  id: string;
  category: string;
  en: string;
  ne: string;
  unit: Unit;
  price: number;
  /** Cost price when known; otherwise estimated from the category margin. */
  cost?: number;
  /** Other names people say or type ("chini", "waiwai"); used in search and by the voice assistant. */
  aliases?: string[];
}

export const CATALOG_CATEGORIES: CatalogCategory[] = [
  { key: "rice", en: "Rice & grains", ne: "चामल र अन्न", margin: 0.08, lowStock: 10 },
  { key: "dal", en: "Lentils & beans", ne: "दाल र गेडागुडी", margin: 0.08, lowStock: 5 },
  { key: "flour", en: "Flour, sugar & salt", ne: "पिठो, चिनी र नुन", margin: 0.07, lowStock: 5 },
  { key: "oil", en: "Oil & ghee", ne: "तेल र घ्यू", margin: 0.07, lowStock: 3 },
  { key: "spices", en: "Spices", ne: "मसला", margin: 0.15, lowStock: 3 },
  { key: "noodles", en: "Noodles", ne: "चाउचाउ", margin: 0.12, lowStock: 10 },
  { key: "snacks", en: "Packaged salty snacks", ne: "प्याकेट खाजा (नुनिलो)", margin: 0.12, lowStock: 5 },
  { key: "biscuits", en: "Biscuits", ne: "बिस्कुट", margin: 0.12, lowStock: 5 },
  { key: "sweets", en: "Chocolate & sweets", ne: "चकलेट र मिठाई", margin: 0.15, lowStock: 5 },
  { key: "drinks", en: "Soft drinks & water", ne: "पेय पदार्थ र पानी", margin: 0.15, lowStock: 6 },
  { key: "tea", en: "Tea, coffee & health drinks", ne: "चिया, कफी र हेल्थ ड्रिंक", margin: 0.12, lowStock: 3 },
  { key: "dairy", en: "Milk & dairy", ne: "दूध र दुग्ध पदार्थ", margin: 0.08, lowStock: 5 },
  { key: "bakery", en: "Bread & eggs", ne: "पाउरोटी र अण्डा", margin: 0.1, lowStock: 10 },
  { key: "personal", en: "Personal care", ne: "साबुन, सर्फ र व्यक्तिगत सामान", margin: 0.15, lowStock: 3 },
  { key: "household", en: "Household cleaning", ne: "घरायसी सरसफाइ", margin: 0.15, lowStock: 3 },
  { key: "other", en: "Daily needs", ne: "दैनिक सामान", margin: 0.2, lowStock: 5 },
];

const item = (
  category: string,
  en: string,
  ne: string,
  unit: Unit,
  price: number,
  aliases: string[] = [],
  cost?: number,
): CatalogItem => ({ id: `${category}:${en}`, category, en, ne, unit, price, aliases, cost });

export const CATALOG_ITEMS: CatalogItem[] = [
  // Rice & grains (per kg)
  item("rice", "Basmati Rice", "बासमती चामल", "kg", 160, ["basmati", "chamal"]),
  item("rice", "Jeera Masino Rice", "जीरा मसिनो चामल", "kg", 110, ["jeera masino", "masino chamal"]),
  item("rice", "Sona Mansuli Rice", "सोना मन्सुली चामल", "kg", 95, ["sona mansuli", "mansuli"]),
  item("rice", "Mota Rice", "मोटा चामल", "kg", 75, ["mota chamal"]),
  item("rice", "Beaten Rice (Chiura)", "चिउरा", "kg", 120, ["chiura", "chiuraa"]),
  item("rice", "Maize Flour (Makai Pitho)", "मकैको पिठो", "kg", 90, ["makai", "makai pitho"]),

  // Lentils & beans (per kg)
  item("dal", "Masoor Dal", "मसुरो दाल", "kg", 170, ["musuro", "masuro", "masoor"]),
  item("dal", "Moong Dal", "मुङ दाल", "kg", 190, ["mung", "moong"]),
  item("dal", "Rahar Dal", "रहर दाल", "kg", 230, ["rahar", "arhar"]),
  item("dal", "Chana Dal", "चना दाल", "kg", 140, ["chana dal"]),
  item("dal", "Black Gram (Mas)", "मास", "kg", 220, ["maas", "mas"]),
  item("dal", "Chickpeas (Chana)", "चना", "kg", 140, ["chana", "kabuli"]),
  item("dal", "Rajma", "राजमा", "kg", 220, ["rajma"]),
  item("dal", "Soybean (Bhatmas)", "भटमास", "kg", 160, ["bhatmas"]),

  // Flour, sugar & salt
  item("flour", "Sugar", "चिनी", "kg", 120, ["chini", "cheeni"]),
  item("flour", "Atta (Wheat Flour)", "आटा", "kg", 75, ["aata", "atta", "gahu pitho"]),
  item("flour", "Maida", "मैदा", "kg", 80, ["maida"]),
  item("flour", "Besan", "बेसन", "kg", 150, ["besan"]),
  item("flour", "Suji", "सुजी", "kg", 90, ["suji", "sooji"]),
  item("flour", "Iodized Salt 1kg", "आयोडिनयुक्त नुन १ केजी", "packet", 30, ["nun", "salt", "khukuri nun"]),

  // Oil & ghee
  item("oil", "Mustard Oil 1L", "तोरीको तेल १ लिटर", "pcs", 340, ["tori tel", "mustard oil", "dhara"]),
  item("oil", "Sunflower Oil 1L", "सूर्यमुखी तेल १ लिटर", "pcs", 290, ["sunflower", "suryamukhi"]),
  item("oil", "Soybean Oil 1L", "भटमासको तेल १ लिटर", "pcs", 260, ["soyabean oil", "bhatmas tel"]),
  item("oil", "Ghee 500ml", "घ्यू ५०० एमएल", "pcs", 650, ["ghiu", "ghee"]),

  // Spices
  item("spices", "Turmeric Powder 100g", "बेसार १०० ग्राम", "packet", 40, ["besar", "haldi"]),
  item("spices", "Chilli Powder 100g", "खुर्सानीको धुलो १०० ग्राम", "packet", 50, ["khursani", "mirch"]),
  item("spices", "Cumin (Jeera) 100g", "जीरा १०० ग्राम", "packet", 80, ["jeera", "jira"]),
  item("spices", "Coriander Powder 100g", "धनियाँको धुलो १०० ग्राम", "packet", 40, ["dhaniya"]),
  item("spices", "Garam Masala 50g", "गरम मसला ५० ग्राम", "packet", 60, ["garam masala"]),
  item("spices", "Meat Masala 50g", "मासु मसला ५० ग्राम", "packet", 80, ["meat masala", "masu masala"]),
  item("spices", "Timur 50g", "टिमुर ५० ग्राम", "packet", 100, ["timur"]),
  item("spices", "Fenugreek (Methi) 100g", "मेथी १०० ग्राम", "packet", 40, ["methi"]),

  // Noodles
  item("noodles", "Wai Wai", "वाइवाइ", "packet", 25, ["waiwai", "wai wai chau chau"]),
  item("noodles", "Wai Wai Quick", "वाइवाइ क्विक", "packet", 30, ["waiwai quick"]),
  item("noodles", "Rara Noodles", "रारा चाउचाउ", "packet", 25, ["rara"]),
  item("noodles", "Mayos Noodles", "मायोस चाउचाउ", "packet", 25, ["mayos"]),
  item("noodles", "Current Noodles", "करेन्ट चाउचाउ", "packet", 30, ["current"]),
  item("noodles", "2PM Noodles", "२ पीएम चाउचाउ", "packet", 25, ["2pm", "two pm"]),

  // Packaged salty snacks
  item("snacks", "Lays Classic Salted", "लेज क्लासिक", "packet", 80, ["lays", "lays chips"], 70),
  item("snacks", "Lays Magic Masala", "लेज म्याजिक मसला", "packet", 80, ["lays masala"], 70),
  item("snacks", "Kurkure Masala Munch", "कुरकुरे", "packet", 50, ["kurkure"]),
  item("snacks", "Cheese Balls", "चिज बल", "packet", 20, ["cheese ball"]),
  item("snacks", "Bhujia 200g", "भुजिया २०० ग्राम", "packet", 130, ["bhujiya", "bhujia"]),
  item("snacks", "Dalmoth 200g", "दालमोठ २०० ग्राम", "packet", 120, ["dalmoth"]),
  item("snacks", "Peanuts", "बदाम", "kg", 320, ["badam", "peanut"]),
  item("snacks", "Chatpate Mix", "चटपटे मिक्स", "packet", 20, ["chatpate"]),

  // Biscuits
  item("biscuits", "Parle-G", "पार्ले-जी", "packet", 10, ["parle", "parle g"]),
  item("biscuits", "Good Day", "गुड डे", "packet", 30, ["goodday"]),
  item("biscuits", "Marie", "मारी बिस्कुट", "packet", 30, ["marie", "mari"]),
  item("biscuits", "Coconut Crunchy", "कोकोनट क्रन्ची", "packet", 20, ["coconut"]),
  item("biscuits", "Hide & Seek", "हाइड एन्ड सिक", "packet", 50, ["hide and seek"]),
  item("biscuits", "Oreo", "ओरियो", "packet", 30, ["oreo"]),
  item("biscuits", "Bourbon", "बोर्बोन", "packet", 30, ["bourbon"]),
  item("biscuits", "Digestive", "डाइजेस्टिभ", "packet", 60, ["digestive"]),

  // Chocolate & sweets
  item("sweets", "Dairy Milk", "डेरी मिल्क", "pcs", 50, ["dairy milk", "cadbury"]),
  item("sweets", "5 Star", "फाइभ स्टार", "pcs", 20, ["five star", "5star"]),
  item("sweets", "KitKat", "किटक्याट", "pcs", 30, ["kitkat", "kit kat"]),
  item("sweets", "Perk", "पर्क", "pcs", 10, ["perk"]),
  item("sweets", "Eclairs", "इक्लेयर्स", "pcs", 2, ["eclairs", "toffee", "chocolate"]),
  item("sweets", "Lollipop", "ललीपप", "pcs", 5, ["lollipop"]),

  // Soft drinks & water
  item("drinks", "Coca-Cola 500ml", "कोका-कोला ५०० एमएल", "pcs", 60, ["coke", "coca cola"]),
  item("drinks", "Coca-Cola 1.5L", "कोका-कोला १.५ लिटर", "pcs", 150, ["coke 1.5", "coke big"]),
  item("drinks", "Fanta 500ml", "फ्यान्टा ५०० एमएल", "pcs", 60, ["fanta"]),
  item("drinks", "Sprite 500ml", "स्प्राइट ५०० एमएल", "pcs", 60, ["sprite"]),
  item("drinks", "Pepsi 500ml", "पेप्सी ५०० एमएल", "pcs", 60, ["pepsi"]),
  item("drinks", "Mountain Dew 500ml", "माउन्टेन ड्यू ५०० एमएल", "pcs", 60, ["dew", "mountain dew"]),
  item("drinks", "Real Juice 1L", "रियल जुस १ लिटर", "pcs", 220, ["real", "juice"]),
  item("drinks", "Frooti", "फ्रुटी", "pcs", 30, ["frooti", "mango"]),
  item("drinks", "Red Bull", "रेड बुल", "pcs", 150, ["redbull"]),
  item("drinks", "Mineral Water 1L", "पिउने पानी १ लिटर", "pcs", 25, ["pani", "water", "bottle pani"]),

  // Tea, coffee & health drinks
  item("tea", "Tokla Tea 200g", "टोकला चिया २०० ग्राम", "packet", 170, ["tokla", "chiya"]),
  item("tea", "CTC Tea 500g", "चिया पत्ती ५०० ग्राम", "packet", 350, ["chiya patti", "tea"]),
  item("tea", "Nescafe Classic 50g", "नेस्काफे ५० ग्राम", "pcs", 300, ["nescafe", "coffee"]),
  item("tea", "Horlicks 500g", "होर्लिक्स ५०० ग्राम", "pcs", 550, ["horlicks"]),
  item("tea", "Bournvita 500g", "बोर्नभिटा ५०० ग्राम", "pcs", 480, ["bournvita"]),

  // Milk & dairy
  item("dairy", "Milk 500ml", "दूध ५०० एमएल", "packet", 55, ["dudh", "milk", "ddc"]),
  item("dairy", "Curd 500g", "दही ५०० ग्राम", "pcs", 90, ["dahi", "curd"]),
  item("dairy", "Paneer 200g", "पनिर २०० ग्राम", "pcs", 180, ["paneer", "panir"]),
  item("dairy", "Butter 100g", "बटर १०० ग्राम", "pcs", 160, ["butter", "makkhan"]),
  item("dairy", "Milk Powder 400g", "धुलो दूध ४०० ग्राम", "pcs", 420, ["milk powder", "dhulo dudh"]),

  // Bread & eggs
  item("bakery", "Egg", "अण्डा", "pcs", 18, ["anda", "egg"]),
  item("bakery", "Bread", "पाउरोटी", "pcs", 80, ["pauroti", "bread"]),
  item("bakery", "Bun", "बन", "pcs", 25, ["bun"]),
  item("bakery", "Rusk", "रस्क", "packet", 60, ["rusk", "toast"]),

  // Personal care
  item("personal", "Lifebuoy Soap", "लाइफबोय साबुन", "pcs", 55, ["lifebuoy", "sabun"]),
  item("personal", "Lux Soap", "लक्स साबुन", "pcs", 60, ["lux"]),
  item("personal", "Dettol Soap", "डेटोल साबुन", "pcs", 75, ["dettol"]),
  item("personal", "Colgate Toothpaste 100g", "कोलगेट १०० ग्राम", "pcs", 120, ["colgate", "manjan"]),
  item("personal", "Pepsodent Toothpaste 100g", "पेप्सोडेन्ट १०० ग्राम", "pcs", 100, ["pepsodent"]),
  item("personal", "Toothbrush", "टुथब्रस", "pcs", 50, ["brush"]),
  item("personal", "Shampoo Sachet", "स्याम्पु पाउच", "pcs", 5, ["shampoo", "sampoo"]),
  item("personal", "Coconut Oil 100ml", "नरिवलको तेल १०० एमएल", "pcs", 120, ["nariwal tel", "parachute"]),
  item("personal", "Sanitary Pads", "स्यानिटरी प्याड", "packet", 120, ["pad", "whisper"]),

  // Household cleaning
  item("household", "Washing Powder 1kg", "धुने पाउडर १ केजी", "packet", 180, ["surf", "wheel", "powder"]),
  item("household", "Washing Bar", "लुगा धुने साबुन", "pcs", 30, ["rin", "bar", "lugadhune sabun"]),
  item("household", "Dishwash Bar", "भाँडा माझ्ने साबुन", "pcs", 30, ["vim", "bhanda"]),
  item("household", "Toilet Cleaner 500ml", "ट्वाइलेट क्लिनर ५०० एमएल", "pcs", 220, ["harpic"]),
  item("household", "Phenyl 1L", "फिनाइल १ लिटर", "pcs", 120, ["phenyl", "finail"]),
  item("household", "Mosquito Coil", "झुल धुप (मच्छर)", "packet", 60, ["coil", "machhar"]),

  // Daily needs
  item("other", "Matchbox", "सलाई", "pcs", 2, ["salai", "match"]),
  item("other", "Candle", "मैनबत्ती", "pcs", 10, ["mainbatti", "candle"]),
  item("other", "Incense Sticks", "धुप", "packet", 20, ["dhup", "agarbatti"]),
  item("other", "AA Battery", "ब्याट्री (AA)", "pcs", 30, ["battery", "betri"]),
  item("other", "Tissue Roll", "टिस्यु रोल", "pcs", 40, ["tissue"]),
];

/** Suggested cost: the item's own, or price minus the category's usual margin. */
export function suggestedCost(entry: CatalogItem): number {
  if (entry.cost !== undefined) return entry.cost;
  const margin = CATALOG_CATEGORIES.find((c) => c.key === entry.category)?.margin ?? 0.12;
  const cost = entry.price * (1 - margin);
  return entry.price >= 20 ? Math.round(cost) : Math.round(cost * 100) / 100;
}

/** Lower-case, no extra spaces, no dashes: "Wai-Wai" ≈ "waiwai" ≈ "wai wai". */
export function searchKey(value: string): string {
  return value.toLowerCase().normalize("NFC").replace(/[\s\-&().]+/g, "");
}

export function matchesSearch(entry: CatalogItem, query: string): boolean {
  const q = searchKey(query);
  if (!q) return true;
  return [entry.en, entry.ne, ...(entry.aliases ?? [])].some((name) => searchKey(name).includes(q));
}
