import Header from '../../shared_components/Header.jsx'
import styles from './HomePage.module.css'

export default function HomePage() {
  return (
    <>
      <Header />
      <main className={styles.content}>
        <h1>Video Web</h1>
      </main>
    </>
  )
}
