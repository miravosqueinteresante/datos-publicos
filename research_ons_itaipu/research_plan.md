# Research Plan: ONS (Brazil) as Data Source for Itaipú Generation

## Main Question
Can we use Brazil's ONS open data portal to reliably obtain Itaipú Binacional generation data for our Paraguay energy connector?

## Subtopics

### 1. ONS Portal & CKAN API Structure
- What is the base URL for the API?
- Is it CKAN-based? What are the endpoints?
- How to search/list datasets?
- Documentation available?

### 2. Itaipú Datasets Available
- What specific datasets exist for Itaipú?
- Generation data ( hourly? daily? monthly?)
- Separation by frequency (50Hz Paraguay / 60Hz Brazil)?
- Supply allocation (Brazil vs Paraguay)?
- Historical depth (how far back?)

### 3. Data Format & Authentication
- CSV download vs REST API?
- API key required? Rate limits?
- Language of API (Portuguese only? English docs?)
- Data freshness (real-time? delayed?)

### 4. Feasibility Assessment
- Can we build a reliable automated connector?
- What are the limitations?
- Comparison with ANDE connector approach
