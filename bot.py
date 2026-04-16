import io
import os
from PIL import Image
import pandas as pd
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

def sprawdz_baze_policji(plik_wejsciowy, plik_wyjsciowy):
    # 1. Wczytanie danych z Excela
    print(f"Wczytywanie pliku {plik_wejsciowy}...")
    try:
        df = pd.read_excel(plik_wejsciowy)
    except FileNotFoundError:
        print("Nie znaleziono pliku Excel! Upewnij się, że nazwa jest poprawna.")
        return

    # Dodanie nowych kolumn na wyniki
    df['Czy_znaleziono'] = 'Brak danych'
    df['Zczytane_informacje'] = ''

    # 2. Konfiguracja Selenium i ChromeDrivera
    print("Uruchamianie przeglądarki Chrome...")
    service = Service(ChromeDriverManager().install())
    options = webdriver.ChromeOptions()
    # options.add_argument('--headless') # Odkomentuj to, jeśli nie chcesz widzieć okna przeglądarki podczas pracy
    
    driver = webdriver.Chrome(service=service, options=options)
    wait = WebDriverWait(driver, 10) # Maksymalny czas oczekiwania na elementy to 10 sekund

    # Adres oficjalnej bazy (przykład dla polskiej policji)
    url = "https://poszukiwani.policja.pl/" 

    # 3. Pętla przechodząca przez każdy rekord w Excelu
    for index, row in df.iterrows():
        imie = str(row['Imię']).strip()
        nazwisko = str(row['Nazwisko']).strip()
        
        # Pomijamy puste wiersze
        if pd.isna(imie) or pd.isna(nazwisko) or imie == 'nan' or nazwisko == 'nan':
            continue

        print(f"Sprawdzam: {imie} {nazwisko}...")

        try:
            # Wejście na stronę
            driver.get(url)
            
            # Oczekujemy, aż pola formularza będą widoczne
            # $x('//*[@id="wyszukiwarka-osob"]/*[2]//label/following-sibling::*//child::*')
            pole_input = wait.until(EC.presence_of_element_located((By.XPATH, '//*[@id="wyszukiwarka-osob"]/*[2]//label/following-sibling::*//child::*'))) 
            # $x('//input[@type="submit"][@value="Szukaj"]')
            przycisk_szukaj = driver.find_element(By.XPATH, '//input[@type="submit"][@value="Szukaj"]')
            
            # Wprowadzanie danych
            pole_input.clear()
            pole_input.send_keys(f"{nazwisko} {imie}")
            
            #input("Naciśnij Enter, aby kontynuować...") # Pauza, żebyś mógł zobaczyć stronę z wynikami przed przejściem dalej
            
            # Kliknięcie szukaj
            przycisk_szukaj.click()
            
            # Czekamy chwilę na przeładowanie strony z wynikami
            time.sleep(3) # Ważne! Nie zmniejszaj zbytnio, żeby serwer Cię nie zablokował
            
            # 4. Sprawdzanie wyników na stronie
            # Zakładamy, że strona zwraca tekst typu "Nie znaleziono poszukiwanego" lub pokazuje listę (np. w tagach <article> czy <li>)
            zrodlo_strony = driver.page_source
            
            if "Brak wyników" in zrodlo_strony or "Nie znaleziono" in zrodlo_strony:
                df.at[index, 'Czy_znaleziono'] = 'NIE'
                df.at[index, 'Zczytane_informacje'] = '-'
            else:
                df.at[index, 'Czy_znaleziono'] = 'TAK'
                
                # Próba wyciągnięcia szczegółów (np. PESEL, Wiek, Rysopis)
                # Musisz zlokalizować klasę CSS, w której strona trzyma dane profilu
                try:
                    # 1. Znajdź element za pomocą XPath
                    element = driver.find_element(By.XPATH, '(//*[@id="wtxt"]/div[5]/ul//child::*/a)[1]')

                    # 2. Pobierz adres URL z atrybutu 'href'
                    url_profilu = element.get_attribute("href")
                    
                    print(f"Znaleziono profil! Przechodzę do szczegółów: {url_profilu}")
                    #input("Naciśnij Enter, aby kontynuować...") # Pauza, żebyś mógł zobaczyć znaleziony link przed przejściem dalej
                    # 3. Przejdź pod wskazany adres
                    driver.get(url_profilu)
                    # Przykładowa nazwa klasy ze szczegółami - DO ZMIANY NA WŁAŚCIWĄ
                    # $x('//p[contains(., "Drugie imię")]/parent::*')
                    szczegoly = driver.find_element(By.XPATH, '//p[contains(., "Drugie imię")]/parent::*').text 
                    df.at[index, 'Zczytane_informacje'] = szczegoly.replace('\n', ' | ') # Zapisujemy wszystko w jednej linii, oddzielone znakiem "|"
                except:
                    df.at[index, 'Zczytane_informacje'] = 'Znaleziono na liście, ale nie udało się zczytać szczegółów z profilu.'

                try:
                    #$x('//p[contains(., "Drugie imię")]/parent::*/preceding-sibling::*[1]')
                    zdjecie = driver.find_element(By.XPATH, '//p[contains(., "Drugie imię")]/parent::*/preceding-sibling::*[1]')

                    # 3. Zrób screenshot elementu w formacie PNG (binarnie)
                    png_data = zdjecie.screenshot_as_png

                    # 4. Konwersja PNG na JPG przy użyciu Pillow
                    image = Image.open(io.BytesIO(png_data))
                    rgb_image = image.convert('RGB')  # JPG nie wspiera przezroczystości (alfa)
                    rgb_image.save(f'poszukiwany_{imie}_{nazwisko}.jpg', 'JPEG')

                    print(f"Screenshot zapisany jako poszukiwany_{imie}_{nazwisko}.jpg")

                    df.at[index, 'Zczytane_informacje'] += f' | Zdjęcie pobrane do lokalizacji pliku: {os.getcwd()}/poszukiwany_{imie}_{nazwisko}.jpg'

                    
                
                except Exception as e:
                    print(f"Nie udało się pobrać zdjęcia dla {imie} {nazwisko}: {e}")
                    # Możesz też zapisać informację o błędzie w Excelu, jeśli chcesz
                    df.at[index, 'Zczytane_informacje'] += ' | Błąd przy pobieraniu zdjęcia'

        except Exception as e:
            print(f"Błąd podczas sprawdzania osoby {imie} {nazwisko}: {e}")
            df.at[index, 'Czy_znaleziono'] = 'BŁĄD SKRYPTU'
            df.at[index, 'Zczytane_informacje'] = 'Sprawdź ręcznie'

    # 5. Zakończenie pracy i zapis
    driver.quit()
    df.to_excel(plik_wyjsciowy, index=False)
    print(f"\nGotowe! Wyniki zostały zapisane do pliku: {plik_wyjsciowy}")

# Uruchomienie bota
if __name__ == "__main__":
    sprawdz_baze_policji('osoby_do_sprawdzenia.xlsx', 'wyniki_poszukiwani.xlsx')