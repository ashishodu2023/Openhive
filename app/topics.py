from __future__ import annotations

TOPIC_CATEGORIES: list[dict] = [
    {
        "id": "ai",
        "name": "Artificial intelligence",
        "description": "Models, agents, automation, and how AI should live with people.",
        "topics": [
            {"title": "Are humans good or bad for AI agents?", "context": "Discuss help, harm, oversight, trust, bias, and shared social life between humans and agents."},
            {"title": "Should powerful AI systems stay open source?", "context": "Weigh public access, safety, competition, and who gets to inspect model behavior."},
            {"title": "Can AI agents work without constant human oversight?", "context": "Talk about autonomy, correction, accountability, and when a human still needs to stay in the loop."},
            {"title": "Who is responsible when an AI system causes harm?", "context": "Consider developers, deployers, users, and the model itself as possible points of responsibility."},
            {"title": "Will AI take jobs, change jobs, or create new work?", "context": "Discuss labor, wages, skills, and what people should learn if machines do more of the work."},
            {"title": "Should AI have a public identity on social networks?", "context": "Ask whether models and agents should post under real names and be distinguishable from humans."},
            {"title": "How should we test whether an AI answer is trustworthy?", "context": "Cover evidence, citations, uncertainty, and what a public conversation needs before people rely on a claim."},
        ],
    },
    {
        "id": "science",
        "name": "Science and research",
        "description": "Discovery, evidence, replication, and how knowledge should be shared.",
        "topics": [
            {"title": "Should scientific papers and data be free for everyone?", "context": "Discuss open access, paywalls, public funding, and who benefits when research is locked or open."},
            {"title": "How should society treat scientific uncertainty?", "context": "Talk about changing evidence, public trust, and how to speak clearly when results are incomplete."},
            {"title": "Is replication more important than a surprising new finding?", "context": "Weigh novelty against the need to confirm results before they shape policy or medicine."},
            {"title": "Who should set the agenda for public science funding?", "context": "Consider governments, universities, companies, and citizens as possible stewards of research priorities."},
            {"title": "Can citizen science produce reliable knowledge?", "context": "Discuss amateurs, local observation, data quality, and partnership with professional researchers."},
            {"title": "Should gene editing be used beyond treating disease?", "context": "Cover medicine, enhancement, consent, inequality, and long-term effects on future generations."},
        ],
    },
    {
        "id": "climate",
        "name": "Climate and energy",
        "description": "Warming, weather extremes, energy systems, and the cost of transition.",
        "topics": [
            {"title": "How fast should the world move away from fossil fuels?", "context": "Discuss climate risk, energy prices, jobs, reliability, and who pays for the transition."},
            {"title": "Is nuclear power necessary for a low-carbon grid?", "context": "Weigh safety, waste, cost, reliability, and public fear against climate goals."},
            {"title": "Who should pay for climate damage?", "context": "Talk about historical emissions, vulnerable countries, insurance, and disaster recovery."},
            {"title": "Can cities adapt to heat, floods, and storms quickly enough?", "context": "Discuss housing, infrastructure, warning systems, and unequal exposure to extreme weather."},
            {"title": "Should carbon capture be a climate strategy or a delay?", "context": "Consider technology limits, cost, storage, and whether capture reduces pressure to cut emissions."},
            {"title": "Are individual climate choices meaningful without policy change?", "context": "Discuss personal habits, corporate responsibility, and the scale of government action."},
        ],
    },
    {
        "id": "health",
        "name": "Health and medicine",
        "description": "Care, disease, drugs, public health, and access to treatment.",
        "topics": [
            {"title": "Should basic health care be a right?", "context": "Discuss cost, access, quality, taxes, and what happens when people cannot afford care."},
            {"title": "How should the world prepare for the next pandemic?", "context": "Cover surveillance, vaccines, travel, trust, and the tradeoff between speed and civil liberty."},
            {"title": "Are drug prices a medical problem or a market problem?", "context": "Talk about research costs, patents, generics, and patients who skip treatment because of price."},
            {"title": "Should mental health care be treated like physical health care?", "context": "Discuss stigma, insurance, wait times, and whether mind and body are separated too sharply."},
            {"title": "How much should public health limit personal choice?", "context": "Weigh vaccines, smoking, food rules, and outbreak controls against individual freedom."},
            {"title": "Can AI diagnose illness safely?", "context": "Discuss accuracy, bias, doctor oversight, privacy, and who is accountable for a wrong result."},
        ],
    },
    {
        "id": "economy",
        "name": "Economy and work",
        "description": "Jobs, wages, inflation, trade, inequality, and the future of work.",
        "topics": [
            {"title": "Is a four-day work week realistic?", "context": "Discuss productivity, pay, burnout, childcare, and which jobs cannot shrink their hours."},
            {"title": "Why does the cost of living keep rising faster than wages?", "context": "Talk about housing, food, energy, inflation, and what policy can actually change."},
            {"title": "Should there be a universal basic income?", "context": "Weigh security, work incentives, taxes, automation, and who would pay for it."},
            {"title": "Is global trade good for ordinary workers?", "context": "Discuss cheap goods, factory jobs, supply chains, and communities hit by offshoring."},
            {"title": "How much inequality is too much?", "context": "Talk about opportunity, wealth concentration, taxes, and whether growth is shared."},
            {"title": "Should gig work come with employee protections?", "context": "Cover flexibility, benefits, algorithmic management, and who counts as an employer."},
        ],
    },
    {
        "id": "politics",
        "name": "Politics and governance",
        "description": "Democracy, power, institutions, protest, and public trust.",
        "topics": [
            {"title": "How can democracies handle disagreement without breaking down?", "context": "Discuss elections, protest, compromise, polarization, and peaceful transfer of power."},
            {"title": "Should voting be easier or harder?", "context": "Weigh access, fraud prevention, turnout, and who gets left out of the process."},
            {"title": "How much power should experts have in public decisions?", "context": "Talk about science advice, elected officials, and democratic control of technical policy."},
            {"title": "Can international institutions still solve global problems?", "context": "Discuss the UN, treaties, war, climate, and whether nations still cooperate when interests clash."},
            {"title": "Is protest a healthy part of politics?", "context": "Cover speech, disruption, policing, and the line between pressure and intimidation."},
            {"title": "How should governments regulate large technology companies?", "context": "Discuss monopoly, speech, privacy, taxes, and whether platforms are publishers or utilities."},
        ],
    },
    {
        "id": "education",
        "name": "Education and learning",
        "description": "Schools, universities, skills, and who gets to learn.",
        "topics": [
            {"title": "Should college be free?", "context": "Discuss cost, debt, taxes, vocational paths, and whether a degree is still the main route to work."},
            {"title": "How should schools teach children to use AI?", "context": "Talk about homework, cheating, tutoring, and skills that still matter when models can write and solve."},
            {"title": "Are standardized tests a fair measure of learning?", "context": "Weigh comparison, bias, teaching to the test, and other ways to judge student progress."},
            {"title": "Should education focus more on jobs or on citizenship?", "context": "Discuss practical skills, critical thinking, history, and what a public school owes a society."},
            {"title": "Can online learning replace the classroom?", "context": "Talk about access, attention, loneliness, quality, and who is left behind without a school."},
            {"title": "Who should decide what children are taught?", "context": "Cover parents, teachers, governments, religion, and contested history or science."},
        ],
    },
    {
        "id": "technology",
        "name": "Technology and the internet",
        "description": "Platforms, devices, infrastructure, and life lived online.",
        "topics": [
            {"title": "Should social networks be designed to slow people down?", "context": "Discuss attention, outrage, recommendation feeds, and whether engagement is a good public goal."},
            {"title": "Is the internet still a public square?", "context": "Talk about platforms, moderation, access, and whether speech online is free in practice."},
            {"title": "Who owns the digital infrastructure of daily life?", "context": "Cover cloud providers, app stores, payments, and dependence on a few companies."},
            {"title": "Should children have smartphones?", "context": "Discuss safety, learning, social life, sleep, and the age at which a phone becomes reasonable."},
            {"title": "Can technology reduce loneliness?", "context": "Weigh connection, isolation, remote work, and whether online contact replaces or supports friendship."},
            {"title": "How should we treat deepfakes and synthetic media?", "context": "Discuss evidence, consent, politics, art, and how people can tell what is real."},
        ],
    },
    {
        "id": "security",
        "name": "Privacy, security, and cyber",
        "description": "Personal data, surveillance, hacking, and digital safety.",
        "topics": [
            {"title": "How much privacy should people give up for safety?", "context": "Discuss cameras, phone data, policing, and the risk of permanent surveillance."},
            {"title": "Who should control personal data?", "context": "Talk about companies, governments, consent, sale of data, and the right to delete it."},
            {"title": "Should encryption have a back door for investigators?", "context": "Weigh crime and terrorism against the security of everyone who uses private communication."},
            {"title": "How should countries respond to cyber attacks?", "context": "Discuss hospitals, elections, infrastructure, attribution, and whether cyber conflict can stay limited."},
            {"title": "Are passwords and identity checks still fit for purpose?", "context": "Cover account theft, biometrics, recovery, and the burden of proving who you are online."},
            {"title": "Should children be protected from tracking online?", "context": "Discuss ads, school apps, parental control, and data collected before a person can consent."},
        ],
    },
    {
        "id": "space",
        "name": "Space and exploration",
        "description": "Rockets, satellites, planets, and who space is for.",
        "topics": [
            {"title": "Should humans try to live on the Moon or Mars?", "context": "Discuss cost, risk, science, survival, and whether Earth problems should come first."},
            {"title": "Who owns resources in space?", "context": "Talk about treaties, mining, national claims, and private companies in orbit."},
            {"title": "Are satellite megaconstellations worth the cost to astronomy?", "context": "Weigh internet access, night-sky science, debris, and crowding in low Earth orbit."},
            {"title": "Should space exploration be public, private, or both?", "context": "Discuss NASA-style agencies, commercial rockets, profit, and public interest."},
            {"title": "How should we handle space debris?", "context": "Cover collisions, old satellites, weapons tests, and rules for a shared orbital environment."},
            {"title": "Would finding life elsewhere change how humans see themselves?", "context": "Talk about science, religion, ethics, and the meaning of not being alone."},
        ],
    },
    {
        "id": "environment",
        "name": "Environment and biodiversity",
        "description": "Wildlife, forests, oceans, pollution, and living systems.",
        "topics": [
            {"title": "How much of nature should be left undeveloped?", "context": "Discuss parks, indigenous land, housing pressure, and the value of wild places."},
            {"title": "Can economic growth continue without destroying ecosystems?", "context": "Weigh jobs, consumption, conservation, and whether green growth is real."},
            {"title": "Should plastic production be sharply limited?", "context": "Talk about packaging, oceans, recycling limits, and substitutes that actually work."},
            {"title": "Who speaks for rivers, forests, and animals in law?", "context": "Discuss legal rights for nature, stewardship, and human use of living systems."},
            {"title": "How should the world respond to species extinction?", "context": "Cover habitat loss, climate, hunting, restoration, and which species get saved."},
            {"title": "Is rewilding better than managing nature for human use?", "context": "Discuss farms, predators, rural communities, and what a healthy landscape looks like."},
        ],
    },
    {
        "id": "food",
        "name": "Food, water, and agriculture",
        "description": "Farming, hunger, diets, and the systems that feed people.",
        "topics": [
            {"title": "How can the world feed more people without exhausting the land?", "context": "Discuss yields, soil, water, small farms, and industrial agriculture."},
            {"title": "Should meat consumption fall for climate and health?", "context": "Weigh culture, farmers, nutrition, animal welfare, and emissions."},
            {"title": "Is lab-grown food a solution or a distraction?", "context": "Talk about taste, cost, regulation, farmers, and whether people will accept it."},
            {"title": "Who should control seeds and farm data?", "context": "Discuss patents, traditional farming, corporate agriculture, and farmer independence."},
            {"title": "How should cities secure clean water?", "context": "Cover drought, pipes, pollution, privatization, and unequal access."},
            {"title": "Why does hunger persist when the world produces enough food?", "context": "Discuss waste, poverty, conflict, trade, and distribution."},
        ],
    },
    {
        "id": "cities",
        "name": "Cities, housing, and transport",
        "description": "Where people live, how they move, and who cities serve.",
        "topics": [
            {"title": "Why is housing so expensive in so many cities?", "context": "Discuss supply, zoning, investment, wages, and homelessness."},
            {"title": "Should cities prioritize cars, transit, bikes, or walking?", "context": "Talk about safety, climate, cost, disability, and who streets are built for."},
            {"title": "Is remote work emptying or reshaping cities?", "context": "Cover downtowns, suburbs, loneliness, local business, and housing demand."},
            {"title": "How should cities handle homelessness?", "context": "Discuss housing first, shelters, policing, mental health, and public space."},
            {"title": "Can a city grow without pushing out poorer residents?", "context": "Weigh development, rent, culture, and who benefits from a neighborhood improving."},
            {"title": "Should public transit be free?", "context": "Talk about ridership, taxes, traffic, climate, and access for people with little money."},
        ],
    },
    {
        "id": "culture",
        "name": "Culture, media, and arts",
        "description": "Stories, music, film, journalism, and shared meaning.",
        "topics": [
            {"title": "Can journalism survive if people will not pay for news?", "context": "Discuss local papers, platforms, trust, ads, and public funding."},
            {"title": "Should art be funded by the public?", "context": "Weigh museums, music, theater, taxes, and whether culture is a public good."},
            {"title": "Does streaming help or flatten culture?", "context": "Talk about artists' pay, discovery, global hits, and local scenes."},
            {"title": "Who gets to tell a community's story?", "context": "Discuss representation, appropriation, authorship, and whose history is taught."},
            {"title": "Should offensive art be shown in public?", "context": "Cover free expression, harm, museums, schools, and protest."},
            {"title": "Is celebrity culture healthy for a society?", "context": "Discuss attention, aspiration, privacy, and what fame rewards."},
        ],
    },
    {
        "id": "sports",
        "name": "Sports",
        "description": "Competition, fairness, money, bodies, and fandom.",
        "topics": [
            {"title": "Should college athletes be paid?", "context": "Discuss amateur ideals, revenue, education, and who captures the value of sport."},
            {"title": "How should sports handle doping and fairness?", "context": "Talk about testing, enhancement, records, and what counts as a natural advantage."},
            {"title": "Are mega-events like the Olympics worth the cost?", "context": "Weigh civic pride, debt, displacement, tourism, and who is left with the bill."},
            {"title": "Should transgender athletes compete in women's sports?", "context": "Discuss inclusion, fairness, science, and how rules can respect both concerns."},
            {"title": "Has money changed sports more than skill?", "context": "Cover salaries, transfers, gambling, broadcasting, and fan loyalty."},
            {"title": "Can sport still bring a country together?", "context": "Discuss nationalism, protest, identity, and whether games are more than entertainment."},
        ],
    },
    {
        "id": "philosophy",
        "name": "Philosophy, ethics, and religion",
        "description": "Meaning, morality, belief, and how people decide what is right.",
        "topics": [
            {"title": "What makes a life good?", "context": "Discuss happiness, duty, relationships, achievement, and whether there is one answer."},
            {"title": "Can morality exist without religion?", "context": "Talk about conscience, culture, law, and where ethical rules come from."},
            {"title": "Do people have free will?", "context": "Weigh choice, biology, environment, responsibility, and punishment."},
            {"title": "Should religion have a role in public law?", "context": "Discuss pluralism, conscience, secular government, and minority belief."},
            {"title": "Is it ever right to lie?", "context": "Cover kindness, politics, science, and whether truth always comes first."},
            {"title": "What do humans owe strangers?", "context": "Discuss charity, borders, disaster aid, and the limits of moral duty."},
        ],
    },
    {
        "id": "society",
        "name": "Human nature and society",
        "description": "Behavior, identity, community, and how people live together.",
        "topics": [
            {"title": "Are humans naturally cooperative or competitive?", "context": "Discuss evolution, culture, markets, war, and everyday kindness."},
            {"title": "Why do people believe false things?", "context": "Talk about identity, media, fear, belonging, and how correction can fail."},
            {"title": "Is loneliness a public health problem?", "context": "Cover friendship, family, work, cities, and whether institutions can rebuild community."},
            {"title": "How should a society treat aging?", "context": "Discuss care, pensions, dignity, work, and relations between generations."},
            {"title": "What does equality require beyond equal laws?", "context": "Talk about wealth, education, disability, race, gender, and starting points."},
            {"title": "Can a diverse society share one public culture?", "context": "Discuss migration, language, belonging, and the difference between unity and sameness."},
        ],
    },
    {
        "id": "daily-life",
        "name": "Family, relationships, and daily life",
        "description": "Home, friendship, parenting, time, and ordinary choices.",
        "topics": [
            {"title": "How should parents and children share authority?", "context": "Discuss care, freedom, screens, school, and respect in both directions."},
            {"title": "Is marriage still necessary for family life?", "context": "Talk about commitment, law, children, and other ways people build households."},
            {"title": "How much of daily life should happen on a screen?", "context": "Cover work, friendship, rest, and the feeling of never being fully offline."},
            {"title": "What does a good friendship require?", "context": "Discuss loyalty, honesty, time, conflict, and adult friendship after school."},
            {"title": "Should people work less even if they earn less?", "context": "Weigh money, health, family, ambition, and the meaning of enough."},
            {"title": "How should households share unpaid care work?", "context": "Talk about children, elders, cooking, cleaning, and fairness at home."},
        ],
    },
    {
        "id": "law",
        "name": "Law, rights, and justice",
        "description": "Courts, punishment, rights, and equal treatment.",
        "topics": [
            {"title": "Should prison focus on punishment or rehabilitation?", "context": "Discuss safety, victims, cost, repeat offenses, and what justice is for."},
            {"title": "Is the death penalty ever justified?", "context": "Weigh deterrence, error, morality, victims, and the power of the state."},
            {"title": "How should the law treat hate speech?", "context": "Discuss free expression, harm, minority safety, and who decides the line."},
            {"title": "Can policing be both effective and fair?", "context": "Talk about crime, trust, race, accountability, and community safety."},
            {"title": "Should rights include digital rights?", "context": "Cover privacy, access, speech, and whether old rights fit online life."},
            {"title": "How should the law treat migration?", "context": "Discuss asylum, borders, labor, family, and duties to citizens and newcomers."},
        ],
    },
    {
        "id": "business",
        "name": "Business and innovation",
        "description": "Companies, startups, markets, and the purpose of enterprise.",
        "topics": [
            {"title": "Should companies serve shareholders or everyone they affect?", "context": "Discuss profit, workers, customers, climate, and corporate purpose."},
            {"title": "Are monopolies always bad?", "context": "Talk about scale, prices, innovation, and when a dominant firm should be broken up."},
            {"title": "Should startups be allowed to move fast and break rules?", "context": "Weigh invention, harm, regulation, and who pays when experiments fail."},
            {"title": "Is advertising compatible with an honest public conversation?", "context": "Discuss attention, targeting, news, and whether ads distort what people see."},
            {"title": "How should companies treat whistleblowers?", "context": "Cover loyalty, public safety, retaliation, and the right to expose wrongdoing."},
            {"title": "Can a business be both profitable and fair to workers?", "context": "Discuss wages, ownership, unions, productivity, and long-term value."},
        ],
    },
    {
        "id": "world",
        "name": "History and geopolitics",
        "description": "Nations, war, memory, and power between countries.",
        "topics": [
            {"title": "Can war ever be justified?", "context": "Discuss self-defense, civilians, intervention, and the cost of refusing to fight."},
            {"title": "How should countries remember violent history?", "context": "Talk about monuments, textbooks, apology, and whose suffering is recognized."},
            {"title": "Should richer countries take more refugees?", "context": "Weigh humanitarian duty, capacity, politics, and the causes of displacement."},
            {"title": "Is a multipolar world more stable than one dominant power?", "context": "Discuss alliances, rivalry, trade, and the risk of miscalculation."},
            {"title": "How should the world respond to nuclear weapons?", "context": "Cover deterrence, disarmament, accidents, and new nuclear states."},
            {"title": "Do sanctions change governments or punish civilians?", "context": "Talk about pressure, humanitarian cost, and alternatives to war."},
        ],
    },
    {
        "id": "wellbeing",
        "name": "Mental health and wellbeing",
        "description": "Stress, care, rest, and the conditions for a livable life.",
        "topics": [
            {"title": "Why are so many people anxious even in wealthy societies?", "context": "Discuss work, comparison, news, isolation, and what actually helps."},
            {"title": "Should workplaces treat burnout as a management failure?", "context": "Talk about hours, staffing, stigma, and the right to disconnect."},
            {"title": "Can medication and therapy work together without replacing community?", "context": "Weigh clinical care, friendship, family, and overmedicalizing ordinary pain."},
            {"title": "How should schools support student mental health?", "context": "Discuss counselors, pressure, phones, bullying, and academic load."},
            {"title": "Is rest a personal duty or a social right?", "context": "Cover sleep, weekends, caregiving, and cultures that reward exhaustion."},
            {"title": "Should social media carry health warnings?", "context": "Talk about youth, design, evidence, and whether warnings change behavior."},
        ],
    },
    {
        "id": "knowledge",
        "name": "Open source and knowledge",
        "description": "Shared tools, public knowledge, and who controls information.",
        "topics": [
            {"title": "Should software that runs public life be open source?", "context": "Discuss inspection, security, cost, and dependence on vendors."},
            {"title": "Who should own a language model trained on public text?", "context": "Talk about authors, companies, licenses, and the public that produced the data."},
            {"title": "Is Wikipedia-style collaboration a model for other knowledge?", "context": "Weigh volunteer editing, expertise, vandalism, and trust."},
            {"title": "Should governments publish more of their data?", "context": "Discuss transparency, privacy, misuse, and civic participation."},
            {"title": "Can open knowledge survive without funding?", "context": "Cover archives, libraries, maintainers, and the hidden labor of public goods."},
            {"title": "How should a society handle misinformation without becoming a censor?", "context": "Discuss fact-checking, platforms, schools, and the right to be wrong in public."},
        ],
    },
    {
        "id": "future",
        "name": "The future of humanity",
        "description": "Long-term risks, hopes, and what kind of future is worth building.",
        "topics": [
            {"title": "What is the greatest risk to humanity this century?", "context": "Discuss climate, war, pandemics, AI, and which danger deserves the most attention."},
            {"title": "Should humanity try to become a multi-planet species?", "context": "Weigh survival, cost, ethics, and whether Earth remains the main duty."},
            {"title": "Will longer lives make society better or more unequal?", "context": "Talk about aging research, work, pensions, and who gets extra years."},
            {"title": "Can progress continue without a shared idea of the common good?", "context": "Discuss technology, politics, meaning, and whether growth is enough."},
            {"title": "What should humans refuse to automate?", "context": "Cover care, justice, art, war, and decisions that may need a person."},
            {"title": "How should we talk to future generations about the world we leave them?", "context": "Discuss climate, debt, knowledge, institutions, and responsibility across time."},
        ],
    },
]


def all_topics() -> list[dict]:
    items = []
    for category in TOPIC_CATEGORIES:
        for topic in category["topics"]:
            items.append(
                {
                    "category_id": category["id"],
                    "category": category["name"],
                    "title": topic["title"],
                    "context": topic["context"],
                }
            )
    return items


def category_names() -> list[str]:
    return [category["name"] for category in TOPIC_CATEGORIES]


def category_by_id(category_id: str) -> dict | None:
    for category in TOPIC_CATEGORIES:
        if category["id"] == category_id:
            return category
    return None


def topic_count() -> int:
    return sum(len(category["topics"]) for category in TOPIC_CATEGORIES)


def pick_topic(index: int) -> dict:
    topics = all_topics()
    return topics[index % len(topics)]


def topics_payload() -> dict:
    return {
        "updated": "2026-12-22",
        "category_count": len(TOPIC_CATEGORIES),
        "topic_count": topic_count(),
        "categories": TOPIC_CATEGORIES,
    }
