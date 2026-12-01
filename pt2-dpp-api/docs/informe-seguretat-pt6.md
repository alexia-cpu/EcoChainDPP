El PT6 havia de lliurar un mòdul de verificació de signatures integrat a l'API i un informe de les mesures de seguretat aplicades. El requisit principal era que un usuari no pogués accedir a les dades d'un altre.

El que més ens preocupava protegir era l'autenticitat dels DPP i dels esdeveniments de la cadena, l'estat de cada envàs (sobretot que no es pugui reciclar dues vegades) i les recompenses en ECO, que és on hi hauria frau. També els comptes dels usuaris i les claus del sistema, perquè qui les tingués podria signar o enviar transaccions en nom nostre.

Pensant en qui podria atacar, vam tenir en compte un ciutadà que vol aconseguir més recompenses, una empresa que vol fer passar un producte per un altre, algú d'Internet mentre la demo està exposada i també un servei nostre que hagués estat compromès.

Els DPP i els esdeveniments són credencials verificables signades amb ES256K, la mateixa corba que fa servir Ethereum, de manera que la signatura també es podria comprovar dins del contracte. Cada empresa té la seva clau pública publicada en un DID, i l'API comprova la capçalera, la signatura, l'esquema, que l'emissor sigui qui diu ser i que les dates siguin vàlides abans d'acceptar res. Si alguna cosa falla, retorna un error amb la llista del que no quadra.

La clau privada de les empreses no arriba mai a l'API, només es registra la pública. La credencial es desa exactament tal com arriba i la seva empremta (sha256) s'ancora a la blockchain, així que qualsevol canvi posterior es detectaria.

Per als usuaris, les contrasenyes es desen amb argon2id i el login respon igual si el correu no existeix o si la contrasenya és incorrecta, per no donar pistes. Hi ha un límit de 5 intents per minut per IP i per correu. El token d'accés dura 15 minuts i el de refresc només es pot fer servir una vegada; si algú intenta reutilitzar-ne un de gastat, entenem que l'han robat i es tanquen totes les sessions d'aquell usuari.

Cada petició comprova el rol i que el recurs sigui teu. Si demanes una cosa d'un altre usuari, l'API respon com si no existís, per no revelar ni tan sols que hi és. El registre públic només crea ciutadans; els comptes d'empresa els crea l'administrador.

Al reciclatge, cada envàs té el seu DPP i només es pot reciclar una vegada, cosa que comprova l'API i també la base de dades. El material que detecta el model d'ML ha de coincidir amb el del DPP signat i amb una confiança mínima del 80 %, si no el dipòsit es rebutja. La recompensa surt del DPP, no de l'ML, així que enganyar la càmera no fa guanyar més. A més, si la mateixa petició arriba dues vegades no es duplica el dipòsit.

El model d'ML s'executa al navegador del punt net, així que en teoria el resultat el podria manipular el client. Ho acceptem perquè només un compte de punt net pot registrar dipòsits i qualsevol resultat es contrasta igualment amb el DPP signat.

La base de dades també fa la seva part: les credencials i els esdeveniments no es poden modificar ni esborrar, i els rols es tornen a comprovar allà, de manera que encara que l'API fallés les regles importants es mantindrien. Totes les consultes són parametritzades.

A més, l'API valida tot el que rep, limita la mida de les peticions per evitar que l'omplin amb dades enormes i no retorna errors amb informació interna. Només accepta peticions des dels orígens que nosaltres permetem. Cap secret és al repositori, i si falta la clau de la plataforma l'API prefereix no acceptar dipòsits abans que registrar-los sense signar. Quan l'usuari no dona una wallet, l'API en genera una però només en guarda l'adreça.

Pel que fa a la blockchain, les transaccions passen per una cua a la base de dades, de manera que si la xarxa cau no es perd res i si es reintenta no es duplica res. Les claus per enviar transaccions són diferents de les de signar credencials.

El contracte només accepta ancoratges d'emissors de confiança. El 26/11 vam trobar que la plataforma no estava registrada com a emissora i els ancoratges dels reciclatges fallaven. Ho vam arreglar a mà a la VM, vam reintentar els dos que faltaven i vam comprovar que l'empremta guardada coincidia amb l'esdeveniment. Les recompenses no es van veure afectades, i va servir per veure que el contracte rebutja qui no està autoritzat, encara que siguem nosaltres mateixos.

Per a la demo, com que la FIB no ens dona IP pública ni domini, vam fer servir un túnel de Tailscale amb HTTPS i un certificat vàlid. Així el mòbil pot fer servir la càmera i les contrasenyes no viatgen en clar. El túnel l'obre la mateixa VM, així que no té cap port obert cap a fora. Vam configurar el proxy perquè l'API vegi la IP real del client i que no es pugui falsificar per saltar-se el límit de login. La blockchain és en una altra VM, només accessible des de la xarxa interna.

També hem revisat la resta de serveis: el pont de la web conserva la IP real del client i la web crida l'API pel mateix origen, el model d'ML s'executa al navegador però sempre es contrasta amb el DPP, i al contracte només l'API pot donar ECO i no es pot reciclar dues vegades el mateix envàs. Vam proposar fixar la recompensa per material dins del contracte, però no s'ha arribat a aplicar. Al CI i a les VM falta un escàner de secrets i les contrasenyes de les VM són febles, tot i que només s'hi pot accedir amb la VPN.

Per provar-ho tot tenim 373 tests automàtics que passen al CI a cada push, a més dels de l'Identity Resolver, i una prova de fum per comprovar el desplegament sense gastar els envasos de la demo.

A la demo del 27/11 vam ensenyar el flux complet, des que el fabricant puja el DPP fins que el ciutadà recicla i rep els ECO, i va funcionar sense problemes. També vam ensenyar diversos atacs: massa intents de login, pujar un DPP o un esdeveniment modificat després de signar-lo, un esdeveniment signat per qui no tocava o fora d'ordre, escanejar coses que no eren el que deia el DPP i reciclar un envàs ja reciclat. Tot es va bloquejar com esperàvem, i vam ensenyar que a la base de dades les contrasenyes només es guarden com a hash.

Hi ha coses que acceptem perquè és un prototip: dependre d'un túnel extern per a l'HTTPS, que tots els clients arribin amb la mateixa IP interna a la VM, que l'API decideixi la quantitat d'ECO, que la classificació la faci el client, que els ECO de les wallets generades no es puguin moure o que les contrasenyes de les VM siguin febles.

Com a treball futur quedaria la revocació de credencials, un QR d'un sol ús per a la sessió del punt net, corregir al codi el registre de la plataforma al contracte, posar l'administrador del contracte en una wallet multisignatura i afegir un escàner de secrets al CI.
