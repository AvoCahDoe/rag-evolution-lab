"""The corpus: human spaceflight, one coherent domain.

Chosen because it is densely cross-referenced - the same astronauts, rockets and
agencies recur across articles - which is exactly what makes multi-hop and graph
retrieval measurably better than flat top-k, and it is a domain a visitor can
sanity-check without expertise.

Kept to ~110 articles so the whole lab indexes in minutes and every plot stays legible.
"""

TITLES: list[str] = [
    # Programmes
    "Apollo program", "Project Mercury", "Project Gemini", "Space Shuttle program",
    "International Space Station", "Artemis program", "Soyuz programme", "Vostok programme",
    "Voskhod programme", "Salyut programme", "Mir", "Skylab", "Shenzhou program",
    "Tiangong space station", "Constellation program", "Commercial Crew Program",
    # Apollo missions
    "Apollo 1", "Apollo 7", "Apollo 8", "Apollo 9", "Apollo 10", "Apollo 11",
    "Apollo 12", "Apollo 13", "Apollo 14", "Apollo 15", "Apollo 16", "Apollo 17",
    "Apollo-Soyuz Test Project",
    # Other notable missions
    "Vostok 1", "Vostok 6", "Voskhod 2", "Soyuz 1", "Soyuz 11", "Gemini 4", "Gemini 8",
    "Mercury-Redstone 3", "Mercury-Atlas 6", "STS-1", "STS-51-L", "STS-107", "STS-125",
    "Artemis 1", "Shenzhou 5", "Expedition 1",
    # People
    "Neil Armstrong", "Buzz Aldrin", "Michael Collins (astronaut)", "Yuri Gagarin",
    "Valentina Tereshkova", "Alexei Leonov", "Alan Shepard", "John Glenn", "Gus Grissom",
    "Ed White (astronaut)", "Roger B. Chaffee", "Jim Lovell", "Jack Swigert",
    "Fred Haise", "Gene Kranz", "Christopher C. Kraft Jr.", "Wernher von Braun",
    "Sergei Korolev", "Katherine Johnson", "Margaret Hamilton (software engineer)",
    "Sally Ride", "Guion Bluford", "Mae Jemison", "Peggy Whitson", "Scott Kelly (astronaut)",
    "Valeri Polyakov", "Yang Liwei", "Chris Hadfield", "Eugene Cernan", "Harrison Schmitt",
    "Deke Slayton", "Thomas P. Stafford", "John Young (astronaut)",
    # Vehicles and hardware
    "Saturn V", "Saturn IB", "Apollo Lunar Module", "Apollo command and service module",
    "Space Shuttle orbiter", "Space Shuttle Solid Rocket Booster",
    "Space Shuttle external tank", "Soyuz (spacecraft)", "Soyuz (rocket family)",
    "Falcon 9", "SpaceX Dragon 2", "Space Launch System", "Orion (spacecraft)",
    "Lunar Roving Vehicle", "Apollo Guidance Computer", "Extravehicular activity",
    "Space suit", "Starship (spacecraft)", "Atlas V", "Titan II GLV", "Redstone (rocket family)",
    "Vulcan Centaur", "Blue Origin New Shepard",
    # Organisations and sites
    "NASA", "Roscosmos", "European Space Agency", "China National Space Administration",
    "SpaceX", "Boeing", "Kennedy Space Center", "Johnson Space Center",
    "Baikonur Cosmodrome", "Marshall Space Flight Center", "Jet Propulsion Laboratory",
    "Vandenberg Space Force Base",
    # Events and concepts
    "Space Race", "Space Shuttle Challenger disaster", "Space Shuttle Columbia disaster",
    "Apollo 13 (film)", "Moon landing", "Lunar orbit rendezvous", "Orbital mechanics",
    "Low Earth orbit", "Trans-lunar injection", "Docking and berthing of spacecraft",
    "Human spaceflight", "Weightlessness", "Space debris",
]
