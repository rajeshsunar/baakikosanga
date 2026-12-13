/**
 * Labels in both languages. The UI shows ONE of them — the user's chosen
 * language (src/i18n/language.tsx). Every label needs both.
 */
export interface Label {
  ne: string;
  en: string;
}

/** Suffix for optional form fields. */
export const OPTIONAL: Label = { ne: "(ऐच्छिक)", en: "(optional)" };

export const labels = {
  appName: { ne: "बाँकीकोसँग", en: "Baaki Ko Sanga" },
  tagline: { ne: "हर-हिसाब को साथी", en: "Your partner for every account" },

  navHome: { ne: "गृह", en: "Home" },
  navStock: { ne: "स्टक", en: "Stock" },
  navHisab: { ne: "हिसाब", en: "Books" },
  navBills: { ne: "बिल", en: "Bills" },
  navAssistant: { ne: "सहायक", en: "Assistant" },

  todaysSales: { ne: "आजको बिक्री", en: "Today's sales" },
  todaysExpenses: { ne: "आजको खर्च", en: "Today's expenses" },
  lowStock: { ne: "कम स्टक", en: "Low stock" },
  recentTransactions: { ne: "हालका कारोबार", en: "Recent transactions" },

  recordSale: { ne: "बिक्री लेख्नुहोस्", en: "Record sale" },
  addExpense: { ne: "खर्च थप्नुहोस्", en: "Add expense" },
  addStock: { ne: "स्टक थप्नुहोस्", en: "Add stock" },
  newBill: { ne: "नयाँ बिल", en: "New bill" },

  comingSoon: { ne: "छिट्टै आउँदैछ", en: "Coming soon" },

  // Auth
  logIn: { ne: "लग इन", en: "Log in" },
  signUp: { ne: "नयाँ खाता", en: "Create account" },
  logOut: { ne: "लग आउट", en: "Log out" },
  email: { ne: "इमेल", en: "Email" },
  password: { ne: "पासवर्ड", en: "Password" },
  yourName: { ne: "तपाईंको नाम", en: "Your name" },
  continueWithGoogle: { ne: "Google बाट जारी राख्नुहोस्", en: "Continue with Google" },

  // Onboarding & business profile
  setUpBusiness: { ne: "आफ्नो व्यवसाय थप्नुहोस्", en: "Set up your business" },
  businessName: { ne: "व्यवसायको नाम", en: "Business name" },
  businessNameNe: { ne: "नेपालीमा नाम", en: "Name in Nepali" },
  businessType: { ne: "व्यवसायको किसिम", en: "Type of business" },
  panNumber: { ne: "प्यान नम्बर", en: "PAN number" },
  address: { ne: "ठेगाना", en: "Address" },
  phone: { ne: "फोन नम्बर", en: "Phone number" },
  save: { ne: "सेभ गर्नुहोस्", en: "Save" },
  getStarted: { ne: "सुरु गरौं", en: "Get started" },

  // Settings
  settings: { ne: "सेटिङ", en: "Settings" },
  businessProfile: { ne: "व्यवसाय विवरण", en: "Business profile" },
  myProfile: { ne: "मेरो विवरण", en: "My profile" },
  language: { ne: "भाषा", en: "Language" },
  staff: { ne: "कर्मचारी", en: "Staff" },
  staffEmail: { ne: "कर्मचारीको इमेल", en: "Staff member's email" },
  addStaff: { ne: "कर्मचारी थप्नुहोस्", en: "Add staff" },
  owner: { ne: "मालिक", en: "Owner" },
  staffRole: { ne: "कर्मचारी", en: "Staff" },

  // Inventory
  addProduct: { ne: "सामान थप्नुहोस्", en: "Add product" },
  editProduct: { ne: "सामान सम्पादन", en: "Edit product" },
  searchProducts: { ne: "सामान खोज्नुहोस्", en: "Search products" },
  productName: { ne: "सामानको नाम", en: "Product name" },
  productNameNe: { ne: "नेपालीमा नाम", en: "Name in Nepali" },
  aliases: { ne: "अरू नाम", en: "Other names" },
  category: { ne: "समूह", en: "Category" },
  newCategory: { ne: "नयाँ समूहको नाम", en: "New category name" },
  unit: { ne: "एकाइ", en: "Unit" },
  sellingPrice: { ne: "बिक्री मूल्य", en: "Selling price" },
  purchasePrice: { ne: "खरिद मूल्य", en: "Purchase price" },
  openingStock: { ne: "अहिले कति छ?", en: "Stock you have now" },
  lowStockAlert: { ne: "कम स्टक सूचना", en: "Low-stock alert at" },
  trackStock: { ne: "स्टक गन्ने", en: "Track stock" },
  inStock: { ne: "स्टकमा", en: "In stock" },
  stockIn: { ne: "स्टक आयो", en: "Stock in" },
  stockOut: { ne: "स्टक घट्यो", en: "Stock out" },
  stockCount: { ne: "गन्ती मिलाउने", en: "Count stock" },
  quantity: { ne: "परिमाण", en: "Quantity" },
  countedQuantity: { ne: "गन्दा कति भेटियो?", en: "How many did you count?" },
  unitCost: { ne: "प्रति एकाइ खरिद मूल्य", en: "Cost per unit" },
  note: { ne: "टिप्पणी", en: "Note" },
  reason: { ne: "कारण", en: "Reason" },
  history: { ne: "स्टक इतिहास", en: "Stock history" },
  confirm: { ne: "पक्का गर्नुहोस्", en: "Confirm" },
  cancel: { ne: "रद्द", en: "Cancel" },
  deactivate: { ne: "निष्क्रिय गर्नुहोस्", en: "Deactivate" },
  reactivate: { ne: "फेरि सक्रिय गर्नुहोस्", en: "Reactivate" },
  deleteProduct: { ne: "सामान हटाउनुहोस्", en: "Delete product" },
  products: { ne: "सामानहरू", en: "Products" },
  outOfStock: { ne: "स्टक सकियो", en: "Out of stock" },
  stockValue: { ne: "स्टकको मूल्य", en: "Stock value" },
  filterAll: { ne: "सबै", en: "All" },
  filterLow: { ne: "कम स्टक", en: "Low stock" },
  filterInactive: { ne: "निष्क्रिय", en: "Inactive" },
  loadMore: { ne: "अझै हेर्नुहोस्", en: "Load more" },
  viewAll: { ne: "सबै हेर्नुहोस्", en: "View all" },

  // Bookkeeping
  recordPurchase: { ne: "खरिद लेख्नुहोस्", en: "Record purchase" },
  addIncome: { ne: "अन्य आम्दानी", en: "Other income" },
  sales: { ne: "बिक्री", en: "Sales" },
  expenses: { ne: "खर्च", en: "Expenses" },
  purchases: { ne: "खरिद", en: "Purchases" },
  otherIncome: { ne: "अन्य आम्दानी", en: "Other income" },
  profit: { ne: "नाफा", en: "Profit" },
  costOfGoods: { ne: "बेचेको सामानको लागत", en: "Cost of goods sold" },
  day: { ne: "दिन", en: "Day" },
  month: { ne: "महिना", en: "Month" },
  items: { ne: "सामानहरू", en: "Items" },
  addItem: { ne: "सामान थप्नुहोस्", en: "Add item" },
  otherItem: { ne: "सूचीमा नभएको सामान", en: "Item not in the list" },
  itemName: { ne: "सामानको नाम", en: "Item name" },
  price: { ne: "मूल्य (प्रति एकाइ)", en: "Price (per unit)" },
  amount: { ne: "रकम", en: "Amount" },
  total: { ne: "जम्मा", en: "Total" },
  paymentMethod: { ne: "भुक्तानी", en: "Payment" },
  customer: { ne: "ग्राहक", en: "Customer" },
  supplier: { ne: "सप्लायर", en: "Supplier" },
  paidTo: { ne: "कसलाई तिर्नुभयो", en: "Paid to" },
  receivedFrom: { ne: "कसबाट आयो", en: "Received from" },
  when: { ne: "कहिले", en: "When" },
  today: { ne: "आज", en: "Today" },
  yesterday: { ne: "हिजो", en: "Yesterday" },
  otherDate: { ne: "अर्को मिति", en: "Other date" },
  date: { ne: "मिति", en: "Date" },
  checkAndSave: { ne: "जाँचेर सेभ गर्नुहोस्", en: "Review and save" },
  change: { ne: "बदल्नुहोस्", en: "Change" },
  voidTransaction: { ne: "रद्द गर्नुहोस्", en: "Void" },
  voidReason: { ne: "रद्द गर्ने कारण", en: "Reason for voiding" },
  voided: { ne: "रद्द गरिएको", en: "Voided" },
  recordedBy: { ne: "लेख्ने", en: "Recorded by" },
  transactions: { ne: "कारोबार", en: "Transactions" },
  noTransactions: { ne: "कुनै कारोबार छैन", en: "No transactions" },
  daily: { ne: "दैनिक", en: "Daily" },
  discount: { ne: "छुट", en: "Discount" },
  subtotal: { ne: "छुट अघिको रकम", en: "Subtotal" },

  // PAN bills
  bill: { ne: "बिल", en: "Bill" },
  bills: { ne: "बिलहरू", en: "Bills" },
  makeBill: { ne: "प्यान बिल बनाउनुहोस्", en: "Make a PAN bill" },
  billNumber: { ne: "बिल नं.", en: "Bill no." },
  customerName: { ne: "ग्राहकको नाम", en: "Customer name" },
  customerPan: { ne: "ग्राहकको प्यान नं.", en: "Customer PAN" },
  customerAddress: { ne: "ग्राहकको ठेगाना", en: "Customer address" },
  customerPhone: { ne: "ग्राहकको फोन", en: "Customer phone" },
  downloadPdf: { ne: "डाउनलोड", en: "Download" },
  print: { ne: "प्रिन्ट", en: "Print" },
  paperSize: { ne: "कागजको साइज", en: "Paper size" },
  billLanguage: { ne: "बिलको भाषा", en: "Bill language" },
  cancelBill: { ne: "बिल रद्द गर्नुहोस्", en: "Cancel bill" },
  cancelReason: { ne: "रद्द गर्ने कारण", en: "Reason for cancelling" },
  cancelled: { ne: "रद्द गरिएको", en: "Cancelled" },
  viewSale: { ne: "बिक्री हेर्नुहोस्", en: "View sale" },
  issuedBy: { ne: "बिल बनाउने", en: "Issued by" },
  inWords: { ne: "अक्षरमा", en: "In words" },
  noBills: { ne: "अहिलेसम्म कुनै बिल छैन", en: "No bills yet" },
} satisfies Record<string, Label>;

export const transactionTypeLabels = {
  sale: { ne: "बिक्री", en: "Sale" },
  purchase: { ne: "खरिद", en: "Purchase" },
  income: { ne: "आम्दानी", en: "Income" },
  expense: { ne: "खर्च", en: "Expense" },
} satisfies Record<string, Label>;

export const paymentLabels = {
  cash: { ne: "नगद", en: "Cash" },
  qr_wallet: { ne: "QR / वालेट", en: "QR / wallet" },
  bank: { ne: "बैंक", en: "Bank" },
  other: { ne: "अन्य", en: "Other" },
} satisfies Record<string, Label>;

export const expenseCategoryLabels = {
  rent: { ne: "भाडा", en: "Rent" },
  salary: { ne: "तलब", en: "Salary" },
  transport: { ne: "ढुवानी / यातायात", en: "Transport" },
  utilities: { ne: "बिजुली / पानी / इन्टरनेट", en: "Utilities" },
  supplies: { ne: "पसलका सामग्री", en: "Shop supplies" },
  repairs: { ne: "मर्मत", en: "Repairs" },
  marketing: { ne: "प्रचार", en: "Marketing" },
  other: { ne: "अन्य", en: "Other" },
} satisfies Record<string, Label>;

export const incomeCategoryLabels = {
  service: { ne: "सेवा शुल्क", en: "Service fee" },
  commission: { ne: "कमिसन", en: "Commission" },
  interest: { ne: "ब्याज", en: "Interest" },
  other: { ne: "अन्य", en: "Other" },
} satisfies Record<string, Label>;

export const unitLabels = {
  pcs: { ne: "वटा", en: "pcs" },
  kg: { ne: "केजी", en: "kg" },
  g: { ne: "ग्राम", en: "g" },
  ltr: { ne: "लिटर", en: "ltr" },
  ml: { ne: "एमएल", en: "ml" },
  packet: { ne: "प्याकेट", en: "packet" },
  box: { ne: "बट्टा", en: "box" },
  plate: { ne: "प्लेट", en: "plate" },
  service: { ne: "सेवा", en: "service" },
} satisfies Record<string, Label>;

export const reasonLabels = {
  opening: { ne: "सुरुको स्टक", en: "Opening stock" },
  purchase: { ne: "खरिद / सामान आयो", en: "Purchase / received" },
  sale: { ne: "बिक्री", en: "Sale" },
  adjustment: { ne: "मिलान", en: "Adjustment" },
  damage: { ne: "बिग्रियो / हरायो", en: "Damaged / lost" },
  return: { ne: "फिर्ता आयो", en: "Returned" },
  void_reversal: { ne: "रद्द गरिएको", en: "Voided" },
} satisfies Record<string, Label>;

export const businessTypeLabels = {
  kirana: { ne: "किराना पसल", en: "Kirana shop" },
  grocery: { ne: "ग्रोसरी", en: "Grocery" },
  restaurant: { ne: "रेस्टुरेन्ट / क्याफे", en: "Restaurant / café" },
  hotel: { ne: "होटल / गेस्टहाउस", en: "Hotel / guesthouse" },
  service: { ne: "सेवा व्यवसाय", en: "Service business" },
  other: { ne: "अन्य", en: "Other" },
} satisfies Record<string, Label>;
