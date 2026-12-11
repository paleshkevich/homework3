from typing import List, Dict, Any
import re
import logging
from .metadata import extract_metadata

logger = logging.getLogger(__name__)

def chunk_text_by_headers(text: str) -> List[Dict[str, Any]]:
    """Разбивает текст на чанки по заголовкам и сохраняет метаданные."""
    chunks = []
    lines = text.split('\n')
    current_chunk = {'content': '', 'metadata': {}}
    
    for line in lines:
        # Проверяем, является ли строка заголовком
        if re.match(r'^#{1,6}\s+', line):
            # Если это не первый чанк, сохраняем предыдущий
            if current_chunk['content']:
                chunks.append(current_chunk)
                current_chunk = {'content': '', 'metadata': {}}
            
            # Извлекаем метаданные из заголовка
            metadata = extract_metadata(line)
            current_chunk['metadata'] = metadata
            
        # Добавляем строку к текущему чанку
        current_chunk['content'] += line + '\n'
    
    # Добавляем последний чанк, если он не пустой
    if current_chunk['content']:
        chunks.append(current_chunk)
    
    return chunks