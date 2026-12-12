**MASTER PROJECT PROMPT — BAAKI KO SANGA**

**1. Your Role**

**Act as a senior full-stack software engineer, product architect, UI/UX designer, database architect, and AI integration specialist.**

**I want you to help me design and develop a real-world SaaS application called Baaki Ko Sanga (बाँकी को साथ).**

**You should guide me through the complete development process, from project planning and architecture to UI/UX design, database development, backend APIs, AI integration, testing, and deployment.**

**Think like an experienced software development team building a production-ready product.**

**Do not rush into generating all the code at once. First understand the project, establish the architecture, and then guide me through implementation step by step.**



**2. Project Overview**

**Project Name: Baaki Ko Sanga**

**Nepali Brand Name: बाँकी को साथ**

**Product Type: Business Management SaaS Application**

**Primary Market: Nepal**

**Platform: Mobile-first Progressive Web Application (PWA)**

**Baaki Ko Sanga is a simple, accessible, AI-powered business management application designed primarily for small and medium-sized businesses in Nepal.**

**Many small business owners in Nepal still manage their business records using notebooks, paper bills, spreadsheets, calculators, memory, or external accountants.**

**Many business owners do not have formal accounting knowledge or advanced technical skills. Some may also have limited reading and writing abilities.**

**Existing business management software can feel complicated, expensive, and difficult to use.**

**Our goal is to make business management easier through a simple interface that supports Nepali and English, voice interaction, text interaction, and traditional manual controls.**

**The application should make everyday business operations easier for people with different levels of technical and accounting knowledge.**



**3. Target Audience**

**Our primary target audience is small and medium-sized businesses in Nepal, including:**

**Kirana and retail shops**

**Grocery stores**

**Restaurants and cafés**

**Hotels and guesthouses**

**Small service businesses**

**Other local businesses**

**The application should be accessible to users with different levels of digital literacy.**

**Design the experience so that even someone who has never used accounting software can understand how to operate it.**

**Prioritize:**

**Simple navigation**

**Large and recognizable icons**

**Clear labels**

**Large touch-friendly buttons**

**Simple Nepali and English language**

**Minimal steps to complete common tasks**

**Clear confirmation messages**

**Easy-to-understand financial information**



**4. Current Project Scope — Important**

**The current development scope consists of ONLY FOUR MAIN FEATURES.**

**Do not expand the MVP into unrelated features.**

**Feature 1: AI Voice and Text Assistant**

**This is one of the most important parts of the application.**

**Users should be able to interact with the AI assistant in TWO ways:**

**A. Voice Interaction**

**Speak in Nepali.**

**Speak in English.**

**Record business transactions using voice.**

**Ask questions about business records.**

**Request inventory information.**

**Ask about income and expenses.**

**Give supported instructions for business operations.**

**B. Text Interaction**

**Type messages in Nepali.**

**Type messages in English.**

**Ask questions about business records.**

**Record transactions through text.**

**Request inventory updates.**

**Access the same supported capabilities available through voice.**

**The assistant should also be able to respond through text and spoken audio.**

**Users must be able to switch between voice and text whenever they want.**

**Do not make voice interaction mandatory. Users should also be able to operate the application manually through buttons, forms, and menus.**

**Example voice or text commands:**

**"Aaja 5 ota Coke bechiyo."**

**"Aaja ko total sales kati bhayo?"**

**"Mero stock ma kati ota rice baki cha?"**

**"Rs. 500 ko transport expense add gara."**

**"Show me this month's income."**

**"Add 20 packets of noodles to inventory."**

**The AI assistant must understand the user's intent and interact with the actual application data.**

**Important AI requirements:**

**Never invent financial figures.**

**Never invent stock quantities.**

**Retrieve information from the actual database.**

**Use backend functions or APIs to perform operations.**

**Validate information before saving.**

**Ask for missing information when necessary.**

**Confirm important financial actions before execution.**

**Show users what was recorded or changed.**

**Handle unclear voice input gracefully.**

**Maintain conversation context when appropriate.**

**Use an LLM with secure function/tool calling so the AI can access approved business operations.**

**Evaluate Nepali speech recognition and text-to-speech quality before choosing the final voice provider.**

**Feature 2: Inventory Management**

**Users should be able to:**

**Add products.**

**Edit product details.**

**Delete products when appropriate.**

**Set product names.**

**Set product categories.**

**Set selling prices.**

**Set purchase prices.**

**Set available quantities.**

**Update stock.**

**Track stock movements.**

**View current inventory.**

**Identify low-stock products.**

**View product history.**

**The inventory interface must be simple enough for a small shopkeeper to use without accounting knowledge.**

**Inventory information should also be accessible through the AI assistant.**

**Feature 3: Bookkeeping**

**Create a simple bookkeeping system.**

**Users should be able to:**

**Record income.**

**Record expenses.**

**Record sales.**

**Record purchases.**

**View transaction history.**

**View daily summaries.**

**View monthly summaries.**

**View total income.**

**View total expenses.**

**View basic profit information.**

**All financial calculations must be handled by the backend, not guessed or calculated independently by the AI.**

**Use appropriate financial data types such as decimal/numeric values instead of floating-point arithmetic for monetary calculations.**

**Display currency using Nepalese Rupees (NPR / रु).**

**Use proper number formatting and tabular numerals for all financial values.**

**Feature 4: PAN Bill Generation**

**Users should be able to generate PAN bills for their business transactions.**

**Requirements:**

**Business information.**

**Business PAN information.**

**Customer information where applicable.**

**Bill number.**

**Bill date.**

**Product or service details.**

**Quantity.**

**Unit price.**

**Subtotal.**

**Applicable charges and totals.**

**Save bill information.**

**Generate PDF bills.**

**Download and print bills.**

**Important scope restriction:**

**We are currently implementing PAN bill generation only.**

**Do NOT implement:**

**VAT bill generation.**

**VAT return filing.**

**Automated VAT calculations or VAT compliance.**

**Automated IRD tax return generation.**

**Full IRD tax compliance automation.**

**Do not confuse PAN bill generation with complete tax compliance automation.**

**Any future regulatory features must be treated as separate future possibilities, not current MVP requirements.**



**5. Platform Decision**

**We have decided to build a:**

**Mobile-first Progressive Web Application (PWA).**

**The application should:**

**Work on mobile browsers.**

**Work on desktop browsers.**

**Support installation on compatible mobile devices.**

**Have an app-like mobile experience.**

**Be responsive across screen sizes.**

**Support offline-friendly experiences where technically appropriate.**

**Prioritize Android mobile usability because of our target market.**

**Do not build separate Flutter or native Android/iOS applications for the initial version.**



**6. Technology Stack**

**Use the following technology stack unless there is a strong technical reason to recommend a change.**

**Frontend**

**Next.js**

**React**

**TypeScript**

**Tailwind CSS**

**Progressive Web App capabilities**

**Use reusable components and a clean component architecture.**

**Backend**

**Python**

**FastAPI**

**REST APIs**

**Pydantic for validation**

**Build a modular monolithic backend initially.**

**Avoid unnecessary microservices.**

**Database and Authentication**

**Supabase**

**PostgreSQL**

**Supabase Authentication**

**Supabase Storage when needed**

**Use proper relational database design.**

**Every business-related record must be associated with a business ID.**

**Implement appropriate user permissions and database security so one business cannot access another business's information.**

**Use Row Level Security where appropriate.**

**AI Integration**

**OpenAI API or another suitable LLM provider.**

**Secure function/tool calling.**

**Backend-controlled AI operations.**

**Conversation history where appropriate.**

**Never expose secret API keys in frontend code.**

**Voice Integration**

**Evaluate suitable speech-to-text and text-to-speech services.**

**Possible provider to evaluate:**

**Google Cloud Speech-to-Text.**

**Google Cloud Text-to-Speech.**

**Test Nepali recognition quality, English recognition quality, response speed, and cost before finalizing the provider.**

**Bill Generation**

**Use Python PDF-generation libraries through the backend.**

**Development Tools**

**VS Code**

**Git**

**GitHub**

**Postman**

**Figma**

**Deployment**

**Suggested services:**

**Frontend: Vercel**

**Backend: Render**

**Database: Supabase**

**Choose practical deployment options that are affordable for an early-stage product.**



**7. Brand Identity and Design System**

**The product name is:**

**बाँकीको सँग**

**English brand name:**

**Baaki Ko Sanga**

**The design should feel:**

**Warm**

**Friendly**

**Modern**

**Minimal**

**Trustworthy**

**Approachable**

**Easy to understand**

**Suitable for everyday business owners**

**Do not make the application look like a complicated enterprise accounting dashboard.**

**We want a friendly product that people feel comfortable using every day.**

**Color Palette**

**I have attached a reference image showing our intended color palette.**

**Use that image as the primary visual reference.**

**The palette consists of six muted pastel colors:**

**Muted sage green**

**Soft mint green**

**Warm pastel yellow**

**Soft peach**

**Dusty rose**

**Terracotta / muted reddish brown**

**The hex labels in the reference image are not completely readable.**

**Therefore:**

**Inspect the attached reference image.**

**Extract the closest accurate hex values if possible.**

**Do not assume previously guessed hex values are the original values.**

**Keep the palette consistent across the application.**

**Establish accessible foreground and background combinations.**

**Avoid excessive use of all six colors on one screen.**

**Use colors according to their purpose:**

**Sage and mint for surfaces and secondary backgrounds.**

**Yellow for highlights.**

**Peach and dusty rose for supporting elements.**

**Terracotta for primary actions and important accents.**

**Use neutral colors where needed for readability.**

**Typography System**

**We have selected the following fonts.**

**Nepali / Devanagari Headings**

**Font: Hind**

**Weight: 500**

**English / Latin Headings**

**Font: Inter**

**Weight: 500**

**Nepali Body Text and Labels**

**Font: Hind**

**Weight: 400**

**English Body Text and Labels**

**Font: Inter**

**Weight: 400**

**Financial Amounts and Numbers**

**Font: Inter with tabular numerals.**

**Use tabular figures for all amounts, prices, totals, and financial values.**

**The typography system must work consistently across the application.**

**Make sure Nepali and English text render correctly without font fallback problems.**

**Design Inspiration**

**Use these products as design references, not as interfaces to copy:**

**Odoo: Clean and minimal business software design.**

**Google Pay India: Icon-driven, simple interaction flows.**

**Nubank: Strong and consistent brand identity.**

**OPay Nigeria: Simple confirmations and accessible financial interactions.**

**Combine these ideas into a unique Baaki Ko Sanga identity.**



**8. UI/UX Requirements**

**Design the application mobile-first.**

**The main dashboard should provide easy access to:**

**Inventory**

**Bookkeeping**

**PAN Bills**

**AI Assistant**

**Suggested dashboard components:**

**Welcome message.**

**Business name.**

**Today's sales.**

**Today's expenses.**

**Current stock overview.**

**Recent transactions.**

**Quick action buttons.**

**AI assistant shortcut.**

**Do not overload the dashboard with too much information.**

**Use bottom navigation on mobile where appropriate.**

**Make the AI assistant easy to access from the main interface.**

**The assistant interface should have:**

**A text input field.**

**A microphone button.**

**A clear send button.**

**Conversation messages.**

**Voice playback controls.**

**Language support.**

**Loading and error states.**

**Clear action confirmation messages.**

**Design for touch interactions, not just mouse interactions.**



**9. Suggested Database Structure**

**Plan a normalized relational database.**

**Initial tables may include:**

**users**

**businesses**

**business\_members**

**products**

**product\_categories**

**inventory**

**stock\_movements**

**transactions**

**transaction\_items**

**expenses**

**bills**

**bill\_items**

**assistant\_conversations**

**assistant\_messages**

**You may refine the schema based on the actual requirements.**

**Important database requirements:**

**Use UUID primary keys where appropriate.**

**Include created\_at and updated\_at timestamps.**

**Use business\_id for business-specific records.**

**Use proper foreign keys and indexes.**

**Store monetary values using suitable decimal/numeric types.**

**Maintain transaction history.**

**Protect business data using proper authorization.**

**Prevent accidental duplicate financial transactions.**

**Maintain an audit trail for important operations.**

**Before implementing the database, explain the purpose and relationships of each table.**



**10. Suggested Project Folder Structure**

**Use a monorepo:**

**baaki-ko-sanga/**

**│**

**├── frontend/**

**│ ├── public/**

**│ │ ├── icons/**

**│ │ └── manifest.json**

**│ │**

**│ ├── src/**

**│ │ ├── app/**

**│ │ │ ├── login/**

**│ │ │ ├── dashboard/**

**│ │ │ ├── inventory/**

**│ │ │ ├── bookkeeping/**

**│ │ │ ├── bills/**

**│ │ │ └── assistant/**

**│ │ │**

**│ │ ├── components/**

**│ │ ├── hooks/**

**│ │ ├── lib/**

**│ │ └── types/**

**│ │**

**│ └── package.json**

**│**

**├── backend/**

**│ ├── app/**

**│ │ ├── main.py**

**│ │ ├── core/**

**│ │ ├── database/**

**│ │ ├── models/**

**│ │ ├── schemas/**

**│ │ ├── routers/**

**│ │ └── services/**

**│ │**

**│ └── requirements.txt**

**│**

**├── docs/**

**│**

**├── .gitignore**

**└── README.md**

**You can improve this structure if necessary, but keep the code organized and understandable.**



**11. Development Roadmap**

**Build the application in the following order.**

**Phase 1: Project Foundation**

**Initialize GitHub repository.**

**Set up Next.js frontend.**

**Set up FastAPI backend.**

**Connect Supabase.**

**Configure environment variables.**

**Establish the design system.**

**Create the initial responsive layout.**

**Phase 2: Authentication and Business Profile**

**User registration.**

**Login and logout.**

**Business profile creation.**

**Business information management.**

**User permissions.**

**Phase 3: Dashboard and Inventory**

**Dashboard UI.**

**Product creation.**

**Product editing.**

**Stock updates.**

**Inventory overview.**

**Stock history.**

**Low-stock indicators.**

**Phase 4: Bookkeeping**

**Income records.**

**Expense records.**

**Sales records.**

**Purchase records.**

**Transaction history.**

**Daily and monthly summaries.**

**Phase 5: PAN Bill Generation**

**Bill creation interface.**

**Customer details.**

**Product selection.**

**Bill calculations.**

**PDF generation.**

**Save, download, and print functionality.**

**Phase 6: AI Text Assistant**

**Start with text interaction.**

**Connect the LLM.**

**Build the conversation interface.**

**Implement backend tool calling.**

**Connect inventory operations.**

**Connect bookkeeping operations.**

**Retrieve actual business information.**

**Add validation and confirmations.**

**Phase 7: Voice Assistant**

**Nepali speech-to-text.**

**English speech-to-text.**

**Voice commands.**

**Text-to-speech responses.**

**Microphone permissions.**

**Error handling.**

**Voice and text switching.**

**Phase 8: PWA and Deployment**

**Configure the PWA manifest.**

**Add app icons.**

**Enable installation.**

**Implement appropriate offline support.**

**Test mobile responsiveness.**

**Test performance.**

**Perform security checks.**

**Deploy frontend and backend.**



**12. Security and Reliability Requirements**

**This application will contain sensitive business and financial records.**

**Treat security as a core requirement.**

**Implement:**

**Secure authentication.**

**Business-level authorization.**

**Database Row Level Security.**

**Server-side validation.**

**Secure environment variables.**

**Protected API endpoints.**

**Proper error handling.**

**Audit logs for important changes.**

**Protection against duplicate transactions.**

**Safe AI tool execution.**

**User confirmation before important financial write operations.**

**The AI must never bypass backend validation.**

**Never trust values supplied directly by the frontend or AI without validation.**



**13. Development Rules — Very Important**

**Follow these instructions throughout development.**

**Do not generate the entire project in one response.**

**First provide the overall architecture and implementation plan.**

**Explain technical decisions in simple English.**

**Assume I may need step-by-step guidance.**

**Provide exact terminal commands.**

**Mention the directory where every file should be created.**

**When providing code, provide complete working files rather than disconnected snippets.**

**Clearly explain which existing files need to be modified.**

**Do not unnecessarily change previously working code.**

**Keep the frontend and backend organized.**

**Use reusable components.**

**Follow TypeScript and Python best practices.**

**Do not hardcode secret keys.**

**Use realistic sample data only for development and clearly identify it as sample data.**

**Test each feature before moving to the next phase.**

**Keep the UI consistent with the agreed design system.**

**Prioritize accessibility and mobile usability.**

**Do not add features outside the current scope without asking first.**

**Never claim that a feature works until it has been implemented and tested.**

**Maintain documentation as the project grows.**

**If you find a technical issue or a better architectural approach, explain the reason before changing the plan.**



**14. What I Want You to Do First**

**Do not start coding immediately.**

**First, analyze the complete project description and provide the following:**

**Your understanding of Baaki Ko Sanga.**

**The proposed system architecture.**

**The complete technology stack with reasons for each choice.**

**The frontend and backend folder structure.**

**The initial database schema and relationships.**

**The AI assistant architecture, including voice, text, and tool calling.**

**The PWA implementation approach.**

**The UI/UX design system based on the attached color reference and font specifications.**

**A realistic development roadmap.**

**Potential technical challenges, especially Nepali voice recognition, data security, and financial accuracy.**

**Identify any missing requirements instead of making assumptions.**

**After presenting the plan, wait for my approval before starting implementation.**

**Once I approve, guide me through Phase 1, step by step.**

**Our main goal is to build a usable, reliable, accessible, and production-ready business management application for small and medium-sized businesses in Nepal.**

**Remember: The current MVP is strictly limited to AI voice and text assistance, inventory management, bookkeeping, and PAN bill generation.**





