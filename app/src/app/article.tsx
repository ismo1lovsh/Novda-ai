import { useQuery } from '@tanstack/react-query';
import { useLocalSearchParams } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { useTranslation } from 'react-i18next';

import { Badge, Box, Btn, H, Loading, Row, Screen, Txt } from '@/components/ui';
import { api } from '@/lib/api';
import { fmtDate } from '@/lib/format';

export default function Article() {
  const { t } = useTranslation();
  const { doc_key = '', article = '', lang } = useLocalSearchParams<{ doc_key?: string; article?: string; lang?: string }>();
  const q = useQuery({ queryKey: ['article', doc_key, article, lang], queryFn: () => api.article(doc_key, article, lang), enabled: !!doc_key });
  if (!q.data) return <Screen>{q.isError ? <Txt>{t('article.notFound')}</Txt> : <Loading />}</Screen>;
  const d = q.data;
  return (
    <Screen edges={['left', 'right', 'bottom']}>
      <H size={18}>{d.doc_title}</H>
      <Row wrap style={{ marginBottom: 10 }}>
        <Badge label={d.article} />
        {d.doc_number ? <Txt size={13} muted>№ {d.doc_number}</Txt> : null}
        {d.doc_date ? <Txt size={13} muted>{d.doc_date}</Txt> : null}
      </Row>
      <Box>
        <Txt selectable size={15}>{d.text}</Txt>
      </Box>
      <Row wrap>
        <Btn kind="soft" icon="open-outline" title={t('card.openLex')} onPress={() => WebBrowser.openBrowserAsync(d.url)} />
        {d.fetched_at ? <Txt size={12} muted>{t('card.updated')}: {fmtDate(d.fetched_at)}</Txt> : null}
      </Row>
    </Screen>
  );
}
