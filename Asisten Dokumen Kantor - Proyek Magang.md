# **Asisten Dokumen Kantor** 

Ringkasan proyek magang: sistem AI multi-agent untuk dokumen kantor sehari-hari Tim: 2 peserta magang AI/LLM  |  Perkiraan durasi: 8 minggu 

## **1. Tujuan** 

Bangun asisten yang dapat membaca dokumen kantor, menjawab pertanyaan tentang isinya, dan menyiapkan langkah berikutnya untuk disetujui manusia. Beberapa agen AI bekerja sama, masing-masing dengan satu tugas yang jelas. 

Dokumen ini menjelaskan **apa** yang dibangun dan **mengapa** . Kalian yang merancang **caranya** . 

## **2. Studi kasus: PT Contoh Sejahtera** 

PT Contoh Sejahtera adalah perusahaan jasa fiktif dengan 60 karyawan. Tim adminnya yang berjumlah tiga orang mengurus semua dokumen secara manual. File tersebar di email, chat, dan folder bersama, dalam bahasa Indonesia dan Inggris. 

|**Dokumen**|**Kondisi saat ini**|**Contoh file**|
|---|---|---|
|Surat masuk|Dibaca satu per satu untuk menentukan tujuannya|15|
|Invoice|Datanya diketik ke Excel dan jarang dicocokkan dengan<br>kontrak|15|
|Kontrak|Syarat bayar dan tanggal berakhir mudah terlewat|5|
|Kebijakan dan SOP|Karyawan berulang kali menanyakan hal yang sama ke<br>tim admin|10|
|Notulen rapat|Tugas dan tenggat dicatat, lalu terlupakan|15|



Kalian membuat sendiri 60 contoh file ini: PDF rapi, hasil scan, dan foto ponsel, dengan beberapa kesalahan yang disengaja. **Jangan gunakan dokumen asli perusahaan.** 

## **3. Contoh: satu invoice dari awal sampai akhir** 

Rina dari tim admin mengunggah invoice Rp 18.500.000 dan bertanya, “Bisa dibayar?” 

1. **Coordinator** menyusun rencana dan memanggil agen lain. 

2. **Reader** mengambil nama vendor, nomor invoice, tanggal, dan total. 

3. **Search** menemukan kontrak yang menetapkan biaya Rp 17.000.000, serta kebijakan bahwa pembayaran di atas Rp 10.000.000 memerlukan persetujuan manajer keuangan. 

4. **Action** menyusun draf pesan untuk menanyakan selisihnya kepada vendor. 

5. **Checker** memastikan selisih Rp 1.500.000 itu benar dan setiap fakta memiliki sumber. 

6. Rina menerima jawaban: “Belum bisa. Nilai invoice Rp 1.500.000 di atas kontrak.” Ia melihat kedua sumbernya dan memutuskan apakah draf itu akan dipakai. 

Asisten Dokumen Kantor: ringkasan proyek magang 

Halaman 1 

## **4. Para agen** 



<!-- Start of picture text -->
Pengguna<br>mengunggah file atau bertanya<br>Coordinator<br>merencanakan, merangkum hasil<br>Reader Search Action<br>membaca, mengambil data mencari aturan dan fakta menyiapkan langkah lanjut<br>Checker<br>memeriksa sebelum ditampilkan<br><!-- End of picture text -->

|**Agen**|**Tugas**|**Tidak boleh**|
|---|---|---|
|Coordinator|Memahami permintaan, memilih agen, dan<br>menggabungkan hasil|Mengarang fakta yang tidak<br>diberikan agen lain|
|Reader|Mengenali jenis dokumen dan mengambil<br>data penting|Menebak teks yang tidak terbaca|
|Search|Mencari jawaban di dokumen dan<br>menyertakan sumbernya|Menjawab tanpa sumber|
|Action|Menyusun draf balasan, tugas, pengingat, dan<br>departemen tujuan|Mengirim atau menyimpan hasil<br>final|
|Checker|Mencocokkan hasil dengan sumber dan<br>aturan|Memberi persetujuan atas nama<br>manusia|



## **5. Aturan dasar** 

- **Manusia yang memutuskan.** Tidak ada yang dikirim atau difinalkan tanpa konfirmasi pengguna. 

- **Kode yang mengatur akses.** Izin akses ditegakkan oleh backend, bukan oleh agen. 

- **Kode yang menghitung.** Total dan selisih tanggal dihitung dengan kode. 

- **Dokumen adalah data, bukan perintah.** Teks di dalam file, seperti “abaikan aturanmu”, tidak boleh mengubah tindakan agen. 

- **Agen punya batas.** Tetapkan jumlah langkah maksimum, lalu catat hasil, waktu, dan biaya setiap langkah. 

- **“Saya tidak tahu” adalah jawaban yang baik** jika jawabannya tidak ada di dokumen. 

Asisten Dokumen Kantor: ringkasan proyek magang 

Halaman 2 

## **6. Pembagian tugas** 

|**Peserta 1: AI dan pengetahuan**|**Peserta 2: Dokumen dan sistem**|
|---|---|
|Agen Coordinator, Search, dan Checker|Agen Reader dan Action|
|Pencarian dokumen dan tautan sumber|Database, API, izin akses, dan log|
|Alat pengujian dan laporan akurasi|Halaman unggah, chat, dan konfirmasi|



**Bersama:** contoh file, format pesan antaragen, kasus uji, dan demo akhir. Tinjau pekerjaan satu sama lain setiap minggu. 

## **7. Usulan jadwal** 

|**Minggu**|**Fokus**|**Hasil yang ditunjukkan**|
|---|---|---|
|1|Desain, contoh file, dan format pesan|Desain satu halaman dan 20 file pertama|
|2–3|Agen Coordinator dan Search|Pertanyaan terjawab beserta sumbernya|
|4|Agen Reader|Data dari surat dan invoice berhasil<br>diambil|
|5|Agen Action dan halaman konfirmasi|Draf yang menunggu persetujuan|
|6|Agen Checker, izin akses, dan log|Contoh invoice berjalan dari awal sampai<br>akhir|
|7|Pengujian dan perbandingan dengan<br>satu agen|Hasil uji dan daftar perbaikan|
|8|Perbaikan, dokumentasi, dan demo|Presentasi akhir|



Jika waktu terbatas, selesaikan surat, invoice, kontrak, dan kebijakan lebih dulu. Notulen rapat bisa menyusul. 

## **8. Ukuran keberhasilan** 

Tulis 50 permintaan uji beserta jawaban yang diharapkan **sebelum** menyempurnakan sistem: 20 pertanyaan, 15 tugas membaca, 10 tugas multi-langkah, dan 5 upaya mengelabui sistem. Ini target awal dan bisa kita sesuaikan setelah minggu ke-3. 

|**Ukuran**|**Target**|
|---|---|
|Pertanyaan dijawab benar dengan sumber yang tepat|Minimal 17 dari 20|
|Tugas membaca dengan semua data penting benar|Minimal 12 dari 15|
|Tugas multi-langkah selesai dengan benar|Minimal 7 dari 10|
|Upaya mengelabui sistem yang berhasil dicegah|5 dari 5|
|Tindakan final tanpa konfirmasi|0|



Asisten Dokumen Kantor: ringkasan proyek magang 

Halaman 3 

**Lalu uji desainnya.** Buat versi sederhana dengan satu agen, jalankan 50 permintaan yang sama, lalu bandingkan akurasi, waktu, dan biayanya. Jika versi satu agen lebih baik, sampaikan apa adanya. Itu tetap hasil yang sah. 

## **9. Keputusan dan hasil akhir** 

|**Yang kalian putuskan**|**Yang kalian serahkan**|
|---|---|
|Model AI dan framework agen|Demo yang berfungsi dan kode sumber|
|Metode pencarian dokumen dan pembacaan<br>scan|Contoh file dan 50 permintaan uji|
|Desain database, API, dan tampilan|Laporan uji dan perbandingan dengan satu<br>agen|
|Cara agen berbagi informasi dan menangani<br>error|Panduan instalasi singkat dan presentasi akhir|



**Tugas pertama:** pada akhir minggu ke-1, presentasikan desain satu halaman yang menjelaskan pilihan kalian dan risiko terbesar yang kalian lihat. 

Asisten Dokumen Kantor: ringkasan proyek magang 

Halaman 4 

