TOPRAK Tarım Platformu için dayanıklı, bağlantı kesintilerine karşı toleranslı ve ileride ölçeklenebilir bir kablosuz haberleşme altyapısı tasarlanmalıdır.

Sistemin temel prensibi şu olmalıdır: İnternet bağlantısı sistemin çalışması için zorunlu olmamalıdır. ESP32 cihazları internet olmasa bile sensörleri okumaya, yerel kontrolleri yapmaya ve verileri kaydetmeye devam etmelidir. İnternet veya dış haberleşme bağlantısı tekrar sağlandığında birikmiş veriler otomatik olarak sunucuya senkronize edilmelidir. Hiçbir bağlantı yönteminin mevcut olmaması durumunda veri kaybı yaşanmaması için yerel tamponlama kullanılmalıdır.

Saha tarafındaki temel cihaz ESP32-S3 olacaktır. ESP32; toprak nemi, hava sıcaklığı, hava nemi, toprak sıcaklığı, ışık, su seviyesi, batarya/gerilim, GPS ve sisteme ileride eklenecek diğer sensörlerden veri toplayabilecek şekilde tasarlanmalıdır.

ESP32 sensörleri yalnızca saatlik olarak okumamalıdır. Sensörler yaklaşık 1 saniyelik kontrol döngüsüyle izlenmelidir. Ancak her saniyede bir verinin sunucuya gönderilmesi gerekmemektedir. 1 saniyelik kontrol mekanizmasının amacı anormal veya kritik durumları mümkün olduğunca hızlı tespit etmektir. Normal çalışma verileri ise varsayılan olarak saatte bir kez kalıcı veri kaydı olarak oluşturulmalıdır.

Örneğin ESP32 her saniye sensör değerlerini kontrol edecek, kritik eşik aşılırsa anında bir olay/alarm kaydı oluşturacaktır. Kritik olaylar normal saatlik veri döngüsünü beklememeli ve mevcut haberleşme kanallarından mümkün olan en hızlı şekilde gönderilmeye çalışılmalıdır. Kritik olay örnekleri; aşırı sıcaklık, kritik toprak nemi, sensör bağlantısının kopması, anormal besleme gerilimi, su seviyesi problemi veya sistem tarafından tanımlanan diğer arıza koşulları olabilir.

Sistemde birden fazla haberleşme yöntemi desteklenmelidir. Bunlar Wi-Fi, LoRa, GSM/4G ve gerektiğinde uydu haberleşmesidir. Ancak bütün haberleşme yöntemlerinin aynı anda sürekli aktif olması gerekmemektedir. Haberleşme sistemi bağlantı durumuna göre uygun yöntemi seçebilecek şekilde tasarlanmalıdır.

Wi-Fi mevcut ve kullanılabilir olduğunda yüksek hızlı ve düşük maliyetli bağlantı olarak tercih edilmelidir. Wi-Fi internet bağlantısı için kullanılabileceği gibi, tamamen yerel ağ oluşturmak için de kullanılabilmelidir. İnternet olmasa bile aynı yerel ağdaki gateway, bilgisayar veya telefon ile saha cihazları arasında haberleşme mümkün olmalıdır.

LoRa, geniş tarım arazisindeki ESP32 sensör düğümlerinin merkezi gateway'e bağlanması için kullanılmalıdır. LoRa internet değildir ve internet bağlantısına ihtiyaç duymadan ESP32 ile gateway arasında uzun mesafeli, düşük veri hızlı haberleşme sağlayabilir. Sensör verileri küçük olduğu için bu haberleşme yöntemi tarımsal sensör ağı için uygun olacaktır. Birden fazla ESP32 aynı gateway'e bağlanabilmelidir. İleride cihaz sayısının artırılabilmesi göz önünde bulundurulmalıdır. LoRa ile yüksek bant genişliği gerektiren görüntü, video veya büyük dosyalar gönderilmeye çalışılmamalıdır.

Gateway, sistemin merkezi saha haberleşme birimi olarak tasarlanmalıdır. Gateway LoRa üzerinden ESP32 cihazlarından veri toplamalı ve dış sistemlerle Wi-Fi, GSM/4G veya gerektiğinde uydu üzerinden haberleşebilmelidir. Gateway ayrıca bağlantı durumunu takip etmeli, hangi bağlantının aktif olduğunu bilmeli ve gönderilemeyen verileri yerel depolamada tamponlamalıdır.

Haberleşme önceliği yapılandırılabilir olmalıdır. Varsayılan mantık Wi-Fi mevcutsa Wi-Fi kullanmak, Wi-Fi kullanılamıyorsa GSM/4G'ye geçmek, GSM/4G de kullanılamıyorsa uygun uydu bağlantısını kritik veriler için kullanmak ve hiçbir dış bağlantı kullanılamıyorsa verileri yerel depolamaya kaydetmek şeklinde olabilir. Bu yapı sabit kodlanmak yerine ileride değiştirilebilecek şekilde modüler tasarlanmalıdır.

İnternet tamamen kesilirse sistem durmamalıdır. Gateway ve ESP32 cihazları ölçüm toplamaya ve yerel işlemleri gerçekleştirmeye devam etmelidir. Gateway, sunucuya gönderilemeyen saatlik ölçümleri, kritik olayları ve gerekli cihaz durumlarını SD kart veya uygun güvenilir yerel depolama üzerinde biriktirmelidir. Bağlantı tekrar sağlandığında sistem daha önce gönderilmemiş kayıtları otomatik olarak sunucuya göndermeli ve başarılı şekilde senkronize edilen kayıtları işaretlemelidir. Aynı verinin tekrar gönderilmesi durumunda MongoDB tarafında duplicate kayıt oluşmasını önlemek için benzersiz cihaz kimliği, zaman damgası ve olay/ölçüm kimliği gibi alanlardan yararlanılmalıdır.

ESP32 tarafında da bağlantı kaybına karşı tamponlama bulunmalıdır. Gateway'e LoRa veya başka bir bağlantı üzerinden ulaşılamadığı durumda kritik olaylar ve gerekli ölçümler ESP32 üzerinde geçici olarak saklanabilmelidir. Bağlantı tekrar kurulduğunda bekleyen kayıtlar sırasıyla gönderilmelidir. Bellek ve flash ömrü dikkate alınarak sürekli gereksiz yazma yapılmamalıdır.

Uydu haberleşmesi sistemin ana veri taşıma yöntemi olarak değil, GSM/4G ve diğer iletişim altyapılarının bulunmadığı durumlarda kritik bir yedek haberleşme kanalı olarak düşünülmelidir. Uydu üzerinden her saniyelik sensör verisinin gönderilmesi hedeflenmemelidir. Bunun yerine kritik alarm olayları, cihazın hayati durum bilgileri ve gerektiğinde küçük veri paketleri gönderilmelidir. Uydu altyapısı kullanılacaksa kullanılacak servis ve modem teknolojisi daha sonraki donanım seçim aşamasında ayrıca değerlendirilmelidir.

Sistemde bağlantı türünün kullanıcıya açıkça gösterilmesi gerekmektedir. TOPRAK web panelinde cihazın çevrimiçi/çevrimdışı durumu, son başarılı haberleşme zamanı, kullanılan bağlantı yöntemi (Wi-Fi, LoRa, GSM/4G, uydu veya yerel depolama), bekleyen senkronizasyon verisi ve son kritik olay bilgileri görüntülenebilmelidir.

ESP32 ile gateway arasındaki haberleşmede cihaz kimliği bulunmalıdır. Her sensör düğümü benzersiz bir device_id ile tanımlanmalıdır. Veri paketlerinde en azından device_id, timestamp, ölçüm tipi/değerleri, paket türü, firmware/version bilgisi ve gerektiğinde batarya/enerji durumu bulunabilecek şekilde genişletilebilir bir veri formatı kullanılmalıdır.

Veri paketleri mümkün olduğunca küçük tutulmalıdır. Saatlik normal ölçüm paketleri ile acil durum paketleri birbirinden ayrılmalıdır. Normal ölçüm paketi tarihsel veri oluştururken, alarm paketi olay kaydı oluşturmalıdır. Bu iki veri türü sunucu tarafında birbirine karıştırılmamalıdır.

TOPRAK backend tarafında Flask tabanlı API mevcut mimariye uygun şekilde kullanılmalıdır. ESP32/gateway tarafından gönderilen veriler API üzerinden alınmalı, doğrulanmalı ve MongoDB'ye kaydedilmelidir. Kritik olayların web arayüzüne hızlı şekilde aktarılması için mevcut/planlanan WebSocket altyapısı kullanılabilir. Web arayüzü kritik olayları normal tarihsel verilerden ayrı olarak gösterebilmelidir.

Örnek normal veri akışı şu şekilde olmalıdır:

ESP32 sensörleri okur → 1 saniyelik lokal kontrol yapılır → normal durumda veri yerel ölçüm tamponuna alınır → saatlik ölçüm paketi oluşturulur → LoRa/Wi-Fi/GSM üzerinden gateway veya API'ye gönderilir → backend veriyi doğrular → MongoDB'ye kaydeder.

Örnek kritik veri akışı şu şekilde olmalıdır:

ESP32 sensörleri okur → kritik durum tespit edilir → acil olay paketi oluşturulur → mevcut en hızlı haberleşme yöntemi kullanılır → gateway üzerinden dış sisteme gönderilir → Flask API olayı kaydeder → WebSocket üzerinden TOPRAK paneline aktarılır → kullanıcıya cihaz, zaman, sensör, değer ve olay türü gösterilir.

Örnek bağlantısız çalışma senaryosu:

ESP32 ölçüm yapar → gateway bağlantısı yoktur → veri yerel tamponda tutulur → kritik olay oluşursa yerel alarm mekanizması çalışır ve olay kaydedilir → bağlantı tekrar kurulur → bekleyen veriler gateway'e aktarılır → gateway dış bağlantıyı bulur → veriler TOPRAK API'ye toplu olarak gönderilir → API kayıtları doğrular → MongoDB'ye işler → senkronizasyon tamamlanır.

Sistem tasarımında modülerlik esas alınmalıdır. Wi-Fi, LoRa, GSM/4G, uydu, sensörler, depolama ve backend iletişim katmanları birbirinden mümkün olduğunca bağımsız modüller olarak tasarlanmalıdır. Böylece ileride ESP32 yerine farklı bir mikrodenetleyici, farklı bir LoRa modülü, farklı bir GSM modemi veya farklı bir uydu modeminin kullanılabilmesi için bütün sistemin yeniden yazılması gerekmemelidir.

Güvenilirlik açısından bağlantı kopmaları, paket kayıpları, cihazın yeniden başlaması, gateway'in yeniden başlaması, elektrik kesintisi, düşük batarya, yanlış/bozuk sensör değeri, tekrar gönderilen paketler ve uzun süreli internet yokluğu test edilmelidir. Sistem yalnızca internet varken çalışan bir IoT sistemi olarak değil, bağlantının sürekli garanti edilemediği tarla koşullarında yerel olarak çalışmaya devam eden bir edge/IoT sistemi olarak geliştirilmelidir.

Temel hedef şudur:

TOPRAK Platformu'nda haberleşme bağlantısı sistemin kendisi olmamalıdır. ESP32 ve saha cihazları yerel olarak çalışmaya devam etmeli, veriyi kaybetmemeli, kritik durumları mümkün olduğunca hızlı tespit etmeli ve mevcut en uygun haberleşme kanalını kullanmalıdır. İnternet mevcutsa veriler buluta aktarılmalı; internet yoksa veriler yerel olarak saklanmalı; LoRa saha içi haberleşmeyi sağlamalı; GSM/4G internet erişimi sağlayabilmeli; uydu ise gerekli durumlarda son haberleşme yedeği olarak kullanılmalıdır. Bağlantı geri geldiğinde sistem otomatik olarak kaldığı yerden devam etmeli ve bekleyen verileri TOPRAK Platformu ile senkronize etmelidir.
